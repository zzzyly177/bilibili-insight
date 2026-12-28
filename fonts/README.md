# 字体说明

本目录内置中文字体，用于图表中文渲染（本地 Windows 与 Streamlit Cloud / Linux 均可用）。

- 字体：Noto Sans CJK SC（Regular）
- 文件：`NotoSansSC-Regular.otf`
- 来源：https://github.com/googlefonts/noto-cjk
- 协议：SIL Open Font License 1.1（允许随项目自由分发）

代码通过 `src/fonts.py` 的 `setup_chinese_font()` 优先加载本目录字体，
找不到时回退到 Windows 系统字体（SimHei / 微软雅黑 / 宋体）。
