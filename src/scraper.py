# -*- coding: utf-8 -*-
"""
B站内容生态与UP主商业价值分析 —— 数据采集模块

数据源（均为 B 站公开接口，真实数据）：
  1. 热门榜   GET /x/web-interface/popular            —— 跨分区热门视频（偏头部样本）
  2. 分区搜索 GET /x/web-interface/wbi/search/type    —— 按关键词搜索（补足非热门样本，避免幸存者偏差）
  3. UP主画像 GET /x/web-interface/card               —— 粉丝数 / 等级 / 认证 / 注册时间

WBI 签名参考社区公开算法（bilibili-API-collect），用于带风控的接口。
搜索接口需携带 buvid3 cookie（先访问首页获取）。
所有采集均带限速与重试，尊重目标站点，仅用于个人学习分析。

运行方式：
    python src/scraper.py            # 采集默认规模（约 400+ 条视频 + 对应 UP 主画像）
    python src/scraper.py --pages 10 --search-per-keyword 15
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import html as _html
import json
import re
import time
import urllib.parse
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parent.parent
RAW_DIR = BASE / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com/",
}

# 分区关键词（搜索用）：覆盖 B 站主要内容品类，兼顾流量区与垂类区
SEARCH_KEYWORDS = [
    "知识", "美食", "游戏", "科技", "生活", "影视", "音乐", "动画", "健身", "数码",
]

# 二级分区 -> 一级大分区 映射规则（按子串匹配），用于归并 B 站过细的 typename
TOP_CATEGORY_RULES = [
    ("美食", ["美食"]),
    ("知识", ["知识", "科学", "科普", "历史", "人文", "财经", "校园", "学习", "教育", "法律"]),
    ("游戏", ["游戏", "单机", "网游", "手游", "电竞", "竞技"]),
    ("科技", ["科技", "互联网"]),
    ("数码", ["数码", "手机", "电脑", "装机", "硬件", "软件", "计算机"]),
    ("生活", ["生活", "日常", "搞笑", "出行", "家居", "亲子", "三农", "Vlog", "旅行", "野生"]),
    ("影视", ["影视", "电影", "电视剧", "纪录片", "剧", "特摄"]),
    ("音乐", ["音乐", "MV", "翻唱", "演奏", "乐评", "电台"]),
    ("动画", ["动画", "手书", "MAD", "MMD", "番剧", "国创"]),
    ("健身", ["健身", "运动", "体育", "减肥", "球"]),
    ("舞蹈", ["舞蹈", "街舞"]),
    ("时尚", ["时尚", "穿搭", "美妆", "潮流"]),
    ("鬼畜", ["鬼畜"]),
    ("资讯", ["资讯", "社会", "热点", "新闻"]),
    ("娱乐", ["娱乐", "明星", "综艺"]),
    ("动物圈", ["动物", "宠物", "萌宠"]),
    ("汽车", ["汽车", "机车"]),
]


def map_top_category(tname: str) -> str:
    """把二级分区名归并到一级大分区，无法识别则返回原值。"""
    t = (tname or "").strip()
    for top, keys in TOP_CATEGORY_RULES:
        if any(k in t for k in keys):
            return top
    return t or "其他"

# WBI 混淆表（公开常量）
_MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35, 27, 43, 5, 49,
    33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13, 37, 48, 7, 16, 24, 55, 40, 61,
    26, 17, 0, 1, 60, 51, 30, 4, 22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36,
    20, 34, 44, 52,
]


class BiliScraper:
    def __init__(self, delay: float = 0.8, master_delay: float = 1.5, retries: int = 4):
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self.delay = delay
        self.master_delay = master_delay
        self.retries = retries
        self._wbi_keys = None
        self._ensure_cookie()

    # ---------- 基础设施 ----------
    def _ensure_cookie(self) -> None:
        """访问首页以获取 buvid3 等基础 cookie（搜索接口依赖）。"""
        try:
            self.session.get("https://www.bilibili.com/", timeout=15)
        except requests.RequestException:
            pass

    def _rotate_session(self) -> None:
        """重建会话获取新的 buvid3，规避按会话累计请求触发的风控。"""
        self.session = requests.Session()
        self.session.headers.update(HEADERS)
        self._wbi_keys = None
        self._ensure_cookie()

    def _get(self, url: str, params: dict | None = None, *, wbi: bool = False) -> dict:
        """带重试与限速的 GET 请求，返回 JSON（要求 code==0）。"""
        params = dict(params or {})
        if wbi:
            params = self._sign(params)
        last_err = None
        for attempt in range(self.retries):
            try:
                resp = self.session.get(url, params=params, timeout=20)
                data = resp.json()
                if data.get("code") == 0:
                    return data
                if data.get("code") in (-352, -412):  # 风控，退避更久
                    time.sleep(5 + attempt * 2)
                last_err = RuntimeError(f"code={data.get('code')} msg={data.get('message')}")
            except (requests.RequestException, ValueError) as e:
                last_err = e
            time.sleep(self.delay)
        raise last_err or RuntimeError("request failed")

    def _get_wbi_keys(self) -> tuple[str, str]:
        """获取 WBI 密钥对（nav 接口可能返回 -101，但密钥字段仍在，故直接解析）。"""
        if self._wbi_keys is None:
            resp = self.session.get(
                "https://api.bilibili.com/x/web-interface/nav", timeout=20)
            data = resp.json()
            wbi = data.get("data", {}).get("wbi_img", {})
            img = wbi.get("img_url", "").rsplit("/", 1)[-1].split(".")[0]
            sub = wbi.get("sub_url", "").rsplit("/", 1)[-1].split(".")[0]
            if not img or not sub:
                raise RuntimeError("无法获取 WBI 密钥")
            self._wbi_keys = (img, sub)
        return self._wbi_keys

    @staticmethod
    def _mixin_key(img_key: str, sub_key: str) -> str:
        raw = img_key + sub_key
        return functools.reduce(lambda s, i: s + raw[i], _MIXIN_KEY_ENC_TAB, "")[:32]

    def _sign(self, params: dict) -> dict:
        img_key, sub_key = self._get_wbi_keys()
        mixin_key = self._mixin_key(img_key, sub_key)
        params = dict(params)
        params["wts"] = int(time.time())
        params = dict(sorted(params.items()))
        params = {
            k: "".join(c for c in str(v) if c not in "!'()*")
            for k, v in params.items()
        }
        query = urllib.parse.urlencode(params)
        params["w_rid"] = hashlib.md5((query + mixin_key).encode()).hexdigest()
        return params

    # ---------- 采集接口 ----------
    def fetch_popular(self, pages: int = 10, ps: int = 20) -> list[dict]:
        """热门榜视频列表（每页 ps 条，共 pages 页）。"""
        videos: list[dict] = []
        for pn in range(1, pages + 1):
            data = self._get(
                "https://api.bilibili.com/x/web-interface/popular",
                {"ps": ps, "pn": pn},
            )
            for item in data["data"]["list"]:
                videos.append(self._flatten_popular(item))
            time.sleep(self.delay)
        return videos

    def fetch_search(self, keywords: list[str], per_keyword: int = 15) -> list[dict]:
        """按关键词搜索视频，补齐非热门样本。"""
        videos: list[dict] = []
        for kw in keywords:
            try:
                data = self._get(
                    "https://api.bilibili.com/x/web-interface/wbi/search/type",
                    {
                        "search_type": "video",
                        "keyword": kw,
                        "page": 1,
                        "page_size": per_keyword,
                        "order": "click",
                    },
                    wbi=True,
                )
                result = data.get("data", {}).get("result") or []
                for item in result:
                    videos.append(self._flatten_search(item))
            except Exception as e:  # 单个关键词失败不影响整体
                print(f"  [warn] 搜索「{kw}」失败: {e}")
            time.sleep(self.delay)
        return videos

    def fetch_masters(self, mids: list[int], rotate_every: int = 30) -> dict[int, dict]:
        """批量获取 UP 主画像（粉丝数 / 等级 / 认证等），按 mid 去重。

        每 rotate_every 个请求重建会话（换 buvid3），避免单会话累计请求触发风控；
        并增量保存，中断也不丢失已采集部分。
        """
        masters: dict[int, dict] = {}
        uniq = sorted(set(mids))
        for i, mid in enumerate(uniq):
            if i > 0 and i % rotate_every == 0:
                self._rotate_session()
            try:
                data = self._get(
                    "https://api.bilibili.com/x/web-interface/card", {"mid": mid}
                )
                card = data.get("data", {}).get("card") or {}
                masters[mid] = {
                    "mid": mid,
                    "name": card.get("name", ""),
                    "follower": data.get("data", {}).get("follower", 0),
                    "level": (card.get("level_info") or {}).get("current_level", 0),
                    "official": (card.get("official") or {}).get("title", ""),
                    "regtime": card.get("regtime", 0),
                    "sign": card.get("sign", ""),
                }
            except Exception as e:
                print(f"  [warn] UP主 mid={mid} 画像获取失败: {e}")
            if (i + 1) % 50 == 0:
                print(f"  ... 已处理 {i + 1}/{len(uniq)} 个 UP 主")
                # 增量保存，避免中断丢失
                (RAW_DIR / "masters.json").write_text(
                    json.dumps(list(masters.values()), ensure_ascii=False, indent=1),
                    encoding="utf-8")
            time.sleep(self.master_delay)
        return masters

    # ---------- 数据整理 ----------
    @staticmethod
    def _clean_title(text: str | None) -> str:
        """去除搜索标题里的 HTML 高亮标签与实体，并压缩空白。"""
        text = re.sub(r"<[^>]+>", "", text or "")
        text = _html.unescape(text)
        return re.sub(r"\s+", " ", text).strip()

    @staticmethod
    def _parse_duration(d) -> int:
        """时长解析：兼容热门榜的整数秒，以及搜索的 'mm:ss' / 'h:mm:ss'（不补零、可为超长直播回放）。"""
        if d is None or d == "":
            return 0
        if isinstance(d, (int, float)):
            return int(d)
        total = 0
        try:
            for i, part in enumerate(reversed(str(d).strip().split(":"))):
                total += int(part) * (60 ** i)
        except ValueError:
            return 0
        return total

    @staticmethod
    def _flatten_popular(item: dict) -> dict:
        stat = item.get("stat") or {}
        owner = item.get("owner") or {}
        return {
            "bvid": item.get("bvid", ""),
            "title": BiliScraper._clean_title(item.get("title")),
            "tname": item.get("tname", ""),
            "category": map_top_category(item.get("tname", "")),
            "duration": BiliScraper._parse_duration(item.get("duration")),
            "pubdate": int(item.get("pubdate") or 0),
            "mid": int(owner.get("mid") or 0),
            "up_name": owner.get("name", ""),
            "view": int(stat.get("view") or 0),
            "danmaku": int(stat.get("danmaku") or 0),
            "reply": int(stat.get("reply") or 0),
            "favorite": int(stat.get("favorite") or 0),
            "coin": int(stat.get("coin") or 0),
            "share": int(stat.get("share") or 0),
            "like": int(stat.get("like") or 0),
            "source": "popular",
        }

    @staticmethod
    def _flatten_search(item: dict) -> dict:
        # 搜索接口字段名与热门榜不同；投币(coin)/分享(share)搜索不返回，置 None
        return {
            "bvid": item.get("bvid", ""),
            "title": BiliScraper._clean_title(item.get("title")),
            "tname": item.get("typename", ""),
            "category": map_top_category(item.get("typename", "")),
            "duration": BiliScraper._parse_duration(item.get("duration")),
            "pubdate": int(item.get("pubdate") or 0),
            "mid": int(item.get("mid") or 0),
            "up_name": item.get("author", ""),
            "view": int(item.get("play") or 0),
            "danmaku": int(item.get("danmaku") or 0),
            "reply": int(item.get("review") or 0),
            "favorite": int(item.get("favorites") or 0),
            "coin": None,
            "share": None,
            "like": int(item.get("like") or 0),
            "source": "search",
        }

    @staticmethod
    def _dedup(videos: list[dict]) -> list[dict]:
        seen: set[str] = set()
        out: list[dict] = []
        for v in videos:
            if v["bvid"] and v["bvid"] not in seen:
                seen.add(v["bvid"])
                out.append(v)
        return out


def _merge_and_save(videos: list[dict], masters: dict[int, dict]) -> None:
    merged = []
    for v in videos:
        m = masters.get(v["mid"], {})
        merged.append({**v, **{k: m.get(k, "") for k in
                               ("follower", "level", "official", "regtime", "sign")}})
    (RAW_DIR / "videos.json").write_text(
        json.dumps(merged, ensure_ascii=False, indent=1), encoding="utf-8")
    (RAW_DIR / "masters.json").write_text(
        json.dumps(list(masters.values()), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[完成] 共 {len(merged)} 条视频 / {len(masters)} 个 UP 主")


def main() -> None:
    parser = argparse.ArgumentParser(description="采集 B 站视频与 UP 主数据")
    parser.add_argument("--pages", type=int, default=10, help="热门榜采集页数（每页 20 条）")
    parser.add_argument("--search-per-keyword", type=int, default=15,
                        help="每个关键词搜索的视频条数")
    parser.add_argument("--masters-only", action="store_true",
                        help="跳过视频采集，仅补采 UP 主画像（复用 data/raw/videos.json）")
    args = parser.parse_args()

    scraper = BiliScraper(delay=0.8)

    if args.masters_only:
        print("== 复用已有视频数据，仅补采 UP 主画像 ==")
        videos = json.loads((RAW_DIR / "videos.json").read_text(encoding="utf-8"))
        mids = [v["mid"] for v in videos if v["mid"]]
        masters = scraper.fetch_masters(mids)
        _merge_and_save(videos, masters)
        return

    print("== 1/3 采集热门榜 ==")
    popular = scraper.fetch_popular(pages=args.pages)
    print(f"  热门榜采集 {len(popular)} 条")

    print("== 2/3 采集分区搜索样本 ==")
    searched = scraper.fetch_search(SEARCH_KEYWORDS, per_keyword=args.search_per_keyword)
    print(f"  搜索采集 {len(searched)} 条")

    videos = scraper._dedup(popular + searched)
    print(f"  去重后共 {len(videos)} 条视频（popular + search）")

    # 先落盘视频部分（含 category），避免后续 UP 主画像风控导致前功尽弃
    (RAW_DIR / "videos.json").write_text(
        json.dumps(videos, ensure_ascii=False, indent=1), encoding="utf-8")
    print("  视频部分已保存 -> data/raw/videos.json")

    print("== 3/3 采集 UP 主画像（限速 + 会话轮换，避免触发风控）==")
    time.sleep(15)
    mids = [v["mid"] for v in videos if v["mid"]]
    masters = scraper.fetch_masters(mids)
    _merge_and_save(videos, masters)
    print("  -> data/raw/videos.json")
    print("  -> data/raw/masters.json")


if __name__ == "__main__":
    main()
