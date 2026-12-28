# -*- coding: utf-8 -*-
"""
跨平台中文字体设置：本地 Windows 与 Streamlit Cloud（Linux）通用。

策略：优先加载仓库内置的 Noto Sans SC（SIL OFL 开源协议，随仓库分发），
找不到时回退到 Windows 系统字体（simhei / 微软雅黑 / 宋体）。
"""
from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as _plt
from matplotlib import font_manager as _fm

_ROOT = Path(__file__).resolve().parent.parent

# (字体文件路径, 字体族名)，按优先级排列
_CANDIDATES = [
    (_ROOT / "fonts" / "NotoSansSC-Regular.otf", "Noto Sans CJK SC"),
    ("C:/Windows/Fonts/simhei.ttf", "SimHei"),
    ("C:/Windows/Fonts/msyh.ttc", "Microsoft YaHei"),
    ("C:/Windows/Fonts/simsun.ttc", "SimSun"),
]


def setup_chinese_font() -> str:
    """设置中文字体，返回最终使用的字体族名。"""
    for path, name in _CANDIDATES:
        p = Path(path)
        if not p.exists():
            continue
        try:
            # addfont 对某些 .otf/.ttc 会返回 None，但字体已注册，忽略返回值
            _fm.fontManager.addfont(str(p))
            _fm.findfont(name, fallback_to_default=False)  # 验证可用
            _plt.rcParams["font.family"] = name
            _plt.rcParams["axes.unicode_minus"] = False
            return name
        except Exception:
            continue
    _plt.rcParams["axes.unicode_minus"] = False
    return "sans-serif"
