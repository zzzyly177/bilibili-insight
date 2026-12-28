# -*- coding: utf-8 -*-
"""
核心分析模块：回答三个业务问题

  1. 分区对比       —— 哪个分区的内容互动质量高 / 流量大
  2. 内容表现归因   —— 高播放、高互动的内容有什么特征（时长 / UP主体量 / 发布时段）
  3. UP主商业价值分层 —— 用「粉丝规模 × 互动质量」把 UP 主分层，支撑商单投放决策

说明：结论均基于关联性观察（描述统计 / 分组对比），不做因果推断。
"""
from __future__ import annotations

import pandas as pd

# 需要至少 N 个样本才纳入分区分组统计，避免小样本噪声
MIN_PARTITION_N = 5


def partition_summary(df: pd.DataFrame) -> pd.DataFrame:
    """一级分区维度汇总：样本量、播放中位数、综合互动率中位数、点赞率中位数。"""
    g = df.groupby("category").agg(
        n=("bvid", "count"),
        median_view=("view", "median"),
        median_engagement=("engagement", "median"),
        median_like_rate=("like_rate", "median"),
    )
    g = g[g["n"] >= MIN_PARTITION_N]
    g = g.sort_values("median_engagement", ascending=False)
    return g.reset_index()


def duration_bins(df: pd.DataFrame) -> pd.DataFrame:
    """时长分组 vs 互动表现。"""
    df = df.copy()
    bins = [0, 3, 10, 30, float("inf")]
    labels = ["<3分钟", "3-10分钟", "10-30分钟", ">30分钟"]
    df["duration_bin"] = pd.cut(df["duration_min"], bins=bins, labels=labels)
    g = df.groupby("duration_bin", observed=True).agg(
        n=("bvid", "count"),
        median_view=("view", "median"),
        median_engagement=("engagement", "median"),
    ).reset_index()
    return g


def follower_tier_summary(df: pd.DataFrame) -> pd.DataFrame:
    """UP主体量（粉丝量级）vs 播放表现。"""
    order = ["头部", "肩部", "腰部", "长尾"]
    g = df.groupby("follower_tier").agg(
        n=("bvid", "count"),
        median_view=("view", "median"),
        median_engagement=("engagement", "median"),
    )
    g = g.reindex([t for t in order if t in g.index]).reset_index()
    return g


def up_value_segmentation(df: pd.DataFrame) -> pd.DataFrame:
    """UP主商业价值分层：以「粉丝规模 × 综合互动率」四象限切分。"""
    up = df.groupby("mid").agg(
        up_name=("up_name", "first"),
        follower=("follower", "max"),
        level=("level", "max"),
        official=("official", "first"),
        n_videos=("bvid", "count"),
        median_view=("view", "median"),
        median_engagement=("engagement", "median"),
    ).reset_index()

    # 以中位数为界划分高低，得到四象限
    f_med = up["follower"].median()
    e_med = up["median_engagement"].median()

    def seg(row) -> str:
        if row["follower"] >= f_med and row["median_engagement"] >= e_med:
            return "头部高价值"
        if row["follower"] >= f_med:
            return "流量大户"
        if row["median_engagement"] >= e_med:
            return "垂类黑马"
        return "长尾"

    up["segment"] = up.apply(seg, axis=1)
    up = up.sort_values(["follower", "median_engagement"], ascending=[False, False])
    return up


def run_analysis(df: pd.DataFrame) -> dict:
    """汇总所有分析结果。"""
    part = partition_summary(df)
    dur = duration_bins(df)
    tier = follower_tier_summary(df)
    seg = up_value_segmentation(df)

    # 关键结论抽取
    top_engage = part.head(3)["category"].tolist()
    top_view = part.sort_values("median_view", ascending=False).head(3)["category"].tolist()

    seg_counts = seg["segment"].value_counts().to_dict()
    heima = seg[seg["segment"] == "垂类黑马"].head(5)["up_name"].tolist()

    insights = {
        "n_videos": int(len(df)),
        "n_partitions": int(df["category"].nunique()),
        "n_up": int(df["mid"].nunique()),
        "median_engagement": float(df["engagement"].median()),
        "top_engage_partitions": top_engage,
        "top_view_partitions": top_view,
        "segmentation_counts": seg_counts,
        "heima_up": heima,
    }
    return {
        "partition": part,
        "duration": dur,
        "tier": tier,
        "segmentation": seg,
        "insights": insights,
    }


def _fmt(x) -> str:
    if pd.isna(x):
        return "  -  "
    if isinstance(x, float):
        return f"{x:.4f}"
    return str(x)


def main() -> None:
    from preprocessing import build_features, load_raw
    df = build_features(load_raw())
    res = run_analysis(df)

    ins = res["insights"]
    print("=" * 60)
    print("B站内容生态与UP主商业价值分析 —— 结论摘要")
    print("=" * 60)
    print(f"样本：{ins['n_videos']} 条视频 / {ins['n_partitions']} 个分区 / {ins['n_up']} 位 UP主")
    print(f"综合互动率中位数：{ins['median_engagement']:.4f}（互动量/播放量）")
    print()
    print("[分区对比] 互动质量 Top3：", "、".join(ins["top_engage_partitions"]))
    print("[分区对比] 流量 Top3：", "、".join(ins["top_view_partitions"]))
    print()
    print("[UP主商业价值分层] 各类数量：", ins["segmentation_counts"])
    print("[垂类黑马（低粉高互动，商单性价比最高）示例]：", "、".join(ins["heima_up"]))
    print()
    print("---- 分区明细 ----")
    print(res["partition"].to_string(index=False))
    print()
    print("---- 时长分组 ----")
    print(res["duration"].to_string(index=False))
    print()
    print("---- 粉丝量级 ----")
    print(res["tier"].to_string(index=False))


if __name__ == "__main__":
    main()
