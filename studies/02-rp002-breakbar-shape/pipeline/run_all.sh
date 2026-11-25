#!/usr/bin/env bash
# RP-002（ブレイク足の形）をデータから順に実行する。先に bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh を実行しておくこと。
set -euo pipefail
cd "$(dirname "$0")"
python3 build_table.py     # 形と成果のテーブル（学習用のみ）→ work/rp002/shape_table.csv
python3 analysis.py        # 記述・定義の探索・判定・確認 → studies/02-rp002-breakbar-shape/results/shape.out・trials.csv
python3 build_page.py      # 報告ページ → studies/02-rp002-breakbar-shape/results/shape_page.html
python3 posthoc_wick.py     # 事後の確認：ブレイク方向のヒゲ比率 → studies/02-rp002-breakbar-shape/results/posthoc_wick.out
