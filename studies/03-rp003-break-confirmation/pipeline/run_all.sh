#!/usr/bin/env bash
# RP-003（ブレイクの確定基準）をデータから順に実行する。先に bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh を実行しておくこと。
set -euo pipefail
cd "$(dirname "$0")"
python3 detect_variants.py   # 手順1：k ごとに検出し直す（数分）→ work/rp003/events_k*.json
python3 build_table.py       # 変種ごとの事象と成果（学習用のみ）→ work/rp003/variants.csv
python3 compare.py           # 手順2：比較と行き先 → studies/03-rp003-break-confirmation/results/compare.out・trials.csv
python3 build_page.py        # 手順3：報告ページ → studies/03-rp003-break-confirmation/results/break_page.html
python3 detect_variants.py --k 0.0   # 手順4の出題用：AOIを初めて終値で越えた足 → work/rp003/events_k0.0.json
python3 detect_variants.py --break-v1   # 手順4の最終確認用：AOIの価格から 0.32×ATR の規則 → work/rp003/events_break_v1.json
# 出題（studies/03-rp003-break-confirmation/results/break_review/round*_items.json・key.csv）は回答と対になる記録なので、ここでは作り直さない。
# 作ったときのコマンド：make_break_round.py --round 3 --design final --seed 20261109（第1・2回は --design bins / r2）
python3 review_round.py --round 2    # 第1〜2回の分析 → studies/03-rp003-break-confirmation/results/break_review/round2_analysis.out
python3 final_check.py               # 第3回（最終確認）の判定 → studies/03-rp003-break-confirmation/results/break_review/round3_analysis.out
