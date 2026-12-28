# -*- coding: utf-8 -*-
"""
可视化模块：生成分析图表（中文），输出到 outputs/ 目录。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")  # 无界面环境
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent.parent
OUT_DIR = BASE / "outputs"
OUT_DIR.mkdir(parents=True, exist_ok=True)

# 中文字体：显式注册 SimHei（单 .ttf，matplotlib 渲染最稳），
# 避免 Microsoft YaHei 的 .ttc 集合字体导致轴标签/标题空白
from matplotlib import font_manager as _fm
for _p in ["C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/simsun.ttc"]:
    try:
        _fm.fontManager.addfont(_p)
    except Exception:
        pass
plt.rcParams["font.family"] = "SimHei"
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.dpi"] = 110

SEG_COLORS = {
    "头部高价值": "#2f6fed",
    "流量大户": "#f0a030",
    "垂类黑马": "#2fbf6f",
    "长尾": "#b0b4bc",
}


def _save(fig, name: str) -> None:
    path = OUT_DIR / name
    fig.tight_layout()
    fig.savefig(path, bbox_inches="tight")
    plt.close(fig)
    print(f"  -> outputs/{name}")


def plot_partition_engagement(part: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(8, max(3, 0.42 * len(part))))
    data = part.sort_values("median_engagement")
    ax.barh(data["category"], data["median_engagement"], color="#2f6fed")
    ax.set_xlabel("综合互动率中位数（互动量 / 播放量）")
    ax.set_title("各一级分区内容互动质量对比")
    ax.grid(axis="x", alpha=0.25)
    _save(fig, "01_partition_engagement.png")


def plot_partition_view_vs_engage(part: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 5.5))
    ax.scatter(part["median_view"], part["median_engagement"],
               s=part["n"] * 2, alpha=0.7, color="#2f6fed")
    for _, r in part.iterrows():
        ax.annotate(r["category"], (r["median_view"], r["median_engagement"]),
                    fontsize=8, xytext=(3, 3), textcoords="offset points")
    ax.set_xscale("log")
    ax.set_xlabel("播放量中位数（log）")
    ax.set_ylabel("综合互动率中位数")
    ax.set_title("分区流量 vs 互动质量（气泡大小=样本量）")
    ax.grid(alpha=0.25)
    _save(fig, "02_partition_view_vs_engage.png")


def plot_duration_engagement(dur: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.bar(dur["duration_bin"].astype(str), dur["median_engagement"],
           color="#2f6fed", width=0.6)
    ax.set_xlabel("视频时长")
    ax.set_ylabel("综合互动率中位数")
    ax.set_title("视频时长与互动表现")
    ax.grid(axis="y", alpha=0.25)
    _save(fig, "03_duration_engagement.png")


def plot_follower_tier_view(tier: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    ax.bar(tier["follower_tier"], tier["median_view"], color="#f0a030", width=0.6)
    ax.set_xlabel("UP主体量（粉丝量级）")
    ax.set_ylabel("播放量中位数")
    ax.set_title("UP主粉丝体量与内容流量（头部效应）")
    ax.grid(axis="y", alpha=0.25)
    _save(fig, "04_follower_tier_view.png")


def plot_up_segmentation(seg: pd.DataFrame) -> None:
    fig, ax = plt.subplots(figsize=(7.5, 5.5))
    f_med = seg["follower"].median()
    e_med = seg["median_engagement"].median()
    for name, color in SEG_COLORS.items():
        sub = seg[seg["segment"] == name]
        ax.scatter(sub["follower"], sub["median_engagement"],
                   s=18, alpha=0.75, color=color, label=f"{name}（{len(sub)}）")
    ax.axvline(f_med, color="#888", linestyle="--", linewidth=0.8)
    ax.axhline(e_med, color="#888", linestyle="--", linewidth=0.8)
    ax.set_xscale("log")
    ax.set_xlabel("粉丝数（log）")
    ax.set_ylabel("综合互动率中位数")
    ax.set_title("UP主商业价值四象限分层")
    ax.legend(loc="best", fontsize=8)
    ax.grid(alpha=0.2)
    _save(fig, "05_up_segmentation.png")


def plot_engagement_distribution(df: pd.DataFrame) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6))
    rates = [
        ("like_rate", "点赞率"),
        ("favorite_rate", "收藏率"),
        ("reply_rate", "评论率"),
    ]
    for ax, (col, label) in zip(axes, rates):
        v = df[col].dropna()
        v = v[v <= v.quantile(0.99)]  # 截断极端值便于观察
        ax.hist(v, bins=40, color="#2f6fed", alpha=0.85)
        ax.set_title(f"{label}分布")
        ax.set_xlabel(label)
        ax.set_ylabel("频次")
    fig.suptitle("互动率分布（截断 99 分位）")
    _save(fig, "06_engagement_distribution.png")


def main() -> None:
    from metrics import run_analysis
    from preprocessing import build_features, load_raw
    df = build_features(load_raw())
    res = run_analysis(df)
    print("生成图表：")
    plot_partition_engagement(res["partition"])
    plot_partition_view_vs_engage(res["partition"])
    plot_duration_engagement(res["duration"])
    plot_follower_tier_view(res["tier"])
    plot_up_segmentation(res["segmentation"])
    plot_engagement_distribution(df)


if __name__ == "__main__":
    main()
