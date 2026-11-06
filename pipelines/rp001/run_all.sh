#!/usr/bin/env bash
# RP-001 の段階1までを、データから順に作り直す。
# 使い方: bash pipelines/rp001/run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
python3 detect_aoi.py --check 50    # AOIのブレイク事象と、先読みの検査
python3 build_table.py              # 変数と成果（成果は探索期間だけ）
python3 baseline.py                 # 条件をそろえたランダムな足
python3 stage1_summary.py           # 段階1の集計 → results/rp001/stage1_summary.out
