# -*- coding: utf-8 -*-
"""
一键运行分析：预处理 → 分析 → 出图

用法：
    python src/scraper.py --pages 8 --search-per-keyword 12   # 先采集数据
    python run.py                                             # 再跑分析 + 出图
    streamlit run app.py                                      # 启动看板
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "src"))

from metrics import main as metrics_main  # noqa: E402
from preprocessing import build_features, load_raw, main as preprocess_main  # noqa: E402
from visualization import main as viz_main  # noqa: E402


def main() -> None:
    df = build_features(load_raw())
    preprocess_main()
    metrics_main()
    viz_main()
    print("\n全部完成。图表见 outputs/，看板运行：streamlit run app.py")


if __name__ == "__main__":
    main()
