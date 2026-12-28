# -*- coding: utf-8 -*-
"""
Streamlit 看板：B站内容生态与UP主商业价值分析

运行：streamlit run app.py
"""
from __future__ import annotations

import os
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

# ---- 中文字体设置（跨平台，失败不阻断应用）----
def _setup_chinese_font() -> None:
    from matplotlib import font_manager as _fm
    _candidates = [
        (str(Path(__file__).parent / "fonts" / "NotoSansSC-Regular.otf"), "Noto Sans CJK SC"),
        ("C:/Windows/Fonts/simhei.ttf", "SimHei"),
        ("C:/Windows/Fonts/msyh.ttc", "Microsoft YaHei"),
    ]
    for _path, _name in _candidates:
        if not os.path.exists(_path):
            continue
        try:
            _fm.fontManager.addfont(_path)
            _fm.findfont(_name, fallback_to_default=False)
            plt.rcParams["font.family"] = _name
            break
        except Exception:
            continue
    plt.rcParams["axes.unicode_minus"] = False

try:
    _setup_chinese_font()
except Exception:
    pass  # 字体加载失败时静默降级，不影响看板主体运行

SEG_COLORS = {"头部高价值": "#2f6fed", "流量大户": "#f0a030",
              "垂类黑马": "#2fbf6f", "长尾": "#b0b4bc"}

st.set_page_config(page_title="B站内容生态与UP主商业价值分析", layout="wide")


@st.cache_data
def load() -> pd.DataFrame:
    df = pd.read_csv(Path(__file__).parent / "data" / "processed" / "features.csv")
    df["pubdate_dt"] = pd.to_datetime(df["pubdate"], unit="s")
    return df


df = load()
st.title("B站内容生态与UP主商业价值分析")
st.caption("基于 B 站公开接口实时采集的真实数据 · 仅用于个人学习分析")

# 侧边栏筛选
st.sidebar.header("筛选")
cats = ["全部"] + sorted(df["category"].dropna().unique().tolist())
cat_choice = st.sidebar.selectbox("一级分区", cats)
tiers = ["全部"] + ["头部", "肩部", "腰部", "长尾"]
ft_choice = st.sidebar.selectbox("UP主体量", tiers)

view = df.copy()
if cat_choice != "全部":
    view = view[view["category"] == cat_choice]
if ft_choice != "全部":
    view = view[view["follower_tier"] == ft_choice]

# KPI
c1, c2, c3, c4 = st.columns(4)
c1.metric("视频样本", f"{len(view):,}")
c2.metric("一级分区数", view["category"].nunique())
c3.metric("UP主数", view["mid"].nunique())
c4.metric("综合互动率中位数", f"{view['engagement'].median():.2%}")

st.markdown("---")

# 分区对比
st.subheader("各一级分区内容互动质量")
part = view.groupby("category").agg(
    n=("bvid", "count"),
    median_view=("view", "median"),
    median_engagement=("engagement", "median"),
).reset_index().sort_values("median_engagement", ascending=False)
fig, ax = plt.subplots(figsize=(8, max(2.5, 0.35 * len(part))))
ax.barh(part["category"], part["median_engagement"], color="#2f6fed")
ax.set_xlabel("综合互动率中位数")
ax.grid(axis="x", alpha=0.25)
st.pyplot(fig)

# 商业价值分层
st.subheader("UP主商业价值分层")
up = view.groupby("mid").agg(
    up_name=("up_name", "first"),
    follower=("follower", "max"),
    n_videos=("bvid", "count"),
    median_view=("view", "median"),
    median_engagement=("engagement", "median"),
).reset_index()
f_med, e_med = up["follower"].median(), up["median_engagement"].median()
up["segment"] = up.apply(
    lambda r: "头部高价值" if (r["follower"] >= f_med and r["median_engagement"] >= e_med)
    else "流量大户" if r["follower"] >= f_med
    else "垂类黑马" if r["median_engagement"] >= e_med else "长尾", axis=1)

fig2, ax2 = plt.subplots(figsize=(7.5, 5))
for name, color in SEG_COLORS.items():
    sub = up[up["segment"] == name]
    ax2.scatter(sub["follower"], sub["median_engagement"], s=16,
                alpha=0.75, color=color, label=f"{name}（{len(sub)}）")
ax2.axvline(f_med, color="#888", linestyle="--", linewidth=0.8)
ax2.axhline(e_med, color="#888", linestyle="--", linewidth=0.8)
ax2.set_xscale("log")
ax2.set_xlabel("粉丝数（log）")
ax2.set_ylabel("综合互动率中位数")
ax2.legend(fontsize=8)
ax2.grid(alpha=0.2)
st.pyplot(fig2)

# 高价值 / 黑马榜单
c_a, c_b = st.columns(2)
with c_a:
    st.markdown("**头部高价值 UP主（Top10）**")
    top = up[up["segment"] == "头部高价值"].sort_values("follower", ascending=False).head(10)
    st.dataframe(top[["up_name", "follower", "n_videos", "median_engagement"]],
                 use_container_width=True)
with c_b:
    st.markdown("**垂类黑马 UP主（低粉高互动，商单性价比高）**")
    heima = up[up["segment"] == "垂类黑马"].sort_values("median_engagement", ascending=False).head(10)
    st.dataframe(heima[["up_name", "follower", "n_videos", "median_engagement"]],
                 use_container_width=True)

st.markdown("---")
st.subheader("样本明细（按播放量排序）")
show = view.sort_values("view", ascending=False)[
    ["title", "tname", "up_name", "follower", "view", "like", "favorite", "engagement"]
].head(100)
st.dataframe(show, use_container_width=True, height=360)
