#!/usr/bin/env bash
# RP-001 の段階1までを、データから順に作り直す。
# 使い方: bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh
set -euo pipefail
cd "$(dirname "$0")"
python3 detect_aoi.py --check 50    # AOIのブレイク事象と、先読みの検査
python3 build_table.py              # 変数と成果（成果は探索期間だけ）
python3 baseline.py                 # 条件をそろえたランダムな足
python3 stage1_summary.py           # 段階1の集計 → studies/01-rp001-aoi-breakbar-sem/results/stage1_summary.out
python3 stage2_measurement.py       # 段階2：AOIの2指標の信頼性 → studies/01-rp001-aoi-breakbar-sem/results/stage2_reliability.out
Rscript stage2_cfa.R                # 段階2：確認的因子分析（R・lavaan）→ studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.out
python3 stage4_gate.py             # 段階4a・4b：指標ごとの確認と関門 → studies/01-rp001-aoi-breakbar-sem/results/stage4_gate.out
python3 build_ext_table.py          # v0.7：伸びの成果のテーブル → work/rp001/ext_table.csv
python3 stage4_ext.py              # 段階4（v0.7）：伸びの予測と関門 → studies/01-rp001-aoi-breakbar-sem/results/stage4_ext.out
python3 build_overview.py          # 現状の説明ページ → studies/01-rp001-aoi-breakbar-sem/results/overview.html
python3 trials.py                   # 試行の記録 → studies/01-rp001-aoi-breakbar-sem/results/trials.csv
