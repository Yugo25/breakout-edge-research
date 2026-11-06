#!/usr/bin/env bash
# RP-003（ブレイクの確定基準）をデータから順に実行する。先に bash pipelines/rp001/run_all.sh を実行しておくこと。
set -euo pipefail
cd "$(dirname "$0")"
python3 detect_variants.py   # 手順1：k ごとに検出し直す（数分）→ work/rp003/events_k*.json
python3 build_table.py       # 変種ごとの事象と成果（学習用のみ）→ work/rp003/variants.csv
python3 compare.py           # 手順2：比較と行き先 → results/rp003/compare.out・trials.csv
python3 build_page.py        # 手順3：報告ページ → results/rp003/break_page.html
python3 detect_variants.py --k 0.0   # 手順4の出題用：AOIを初めて終値で越えた足 → work/rp003/events_k0.0.json
