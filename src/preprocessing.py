# -*- coding: utf-8 -*-
"""
数据清洗与特征工程：把采集的原始视频数据加工成可分析的宽表。

输入：data/raw/videos.json（采集模块产出）
输出：data/processed/features.csv

核心特征：
  - 互动率（每播放量）：点赞率 / 收藏率 / 评论率 / 弹幕率 / 投币率 / 分享率
  - 综合互动率 engagement = (点赞 + 收藏 + 评论 + 弹幕) / 播放
  - 粉丝量级 follower_tier：头部 / 肩部 / 腰部 / 长尾
"""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
RAW_DIR = BASE / "data" / "raw"
PROC_DIR = BASE / "data" / "processed"
PROC_DIR.mkdir(parents=True, exist_ok=True)


def load_raw() -> pd.DataFrame:
    with open(RAW_DIR / "videos.json", encoding="utf-8") as f:
        data = json.load(f)
    return pd.DataFrame(data)


def _safe_rate(num: pd.Series, den: pd.Series) -> pd.Series:
    """计算每播放互动率，避免除零。"""
    den = den.replace(0, np.nan)
    return num / den


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()

    # 基础转换
    df["duration_min"] = df["duration"] / 60
    df["pubdate_dt"] = pd.to_datetime(df["pubdate"], unit="s")
    df["pub_hour"] = df["pubdate_dt"].dt.hour

    # 互动率（每播放量）
    df["like_rate"] = _safe_rate(df["like"], df["view"])
    df["favorite_rate"] = _safe_rate(df["favorite"], df["view"])
    df["reply_rate"] = _safe_rate(df["reply"], df["view"])
    df["danmaku_rate"] = _safe_rate(df["danmaku"], df["view"])
    df["coin_rate"] = _safe_rate(df["coin"], df["view"])
    df["share_rate"] = _safe_rate(df["share"], df["view"])

    # 综合互动率（两来源共有的四个互动维度）
    interact = df["like"] + df["favorite"] + df["reply"] + df["danmaku"]
    df["engagement"] = _safe_rate(interact, df["view"])

    # 粉丝量级分层
    def tier(f: float) -> str:
        if f >= 1_000_000:
            return "头部"
        if f >= 100_000:
            return "肩部"
        if f >= 10_000:
            return "腰部"
        return "长尾"

    df["follower_tier"] = df["follower"].apply(tier)

    # 清洗：剔除无播放量、无分区的脏数据
    df = df[df["view"] > 0].copy()
    df = df[df["tname"].astype(str).str.strip() != ""].copy()
    df = df.drop_duplicates(subset=["bvid"]).copy()

    return df


def main() -> None:
    df = build_features(load_raw())
    df.to_csv(PROC_DIR / "features.csv", index=False, encoding="utf-8-sig")
    print(f"[预处理完成] {len(df)} 条有效视频 -> data/processed/features.csv")
    print(f"  一级分区数: {df['category'].nunique()}")
    print(f"  UP主数: {df['mid'].nunique()}")
    print(f"  粉丝量级分布:\n{df['follower_tier'].value_counts().to_string()}")


if __name__ == "__main__":
    main()
