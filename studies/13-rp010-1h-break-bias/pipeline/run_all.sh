#!/usr/bin/env bash
# RP-010：R6 の 1h の確定ブレイクのあとの値動きを、ブレイクのない 1h 足と比べる（探索期間のみ、約1分）。
set -euo pipefail
cd "$(dirname "$0")/../../.."
python3 studies/13-rp010-1h-break-bias/pipeline/run.py
rm -f studies/13-rp010-1h-break-bias/results/trials.csv
python3 studies/13-rp010-1h-break-bias/pipeline/analyze.py
python3 studies/13-rp010-1h-break-bias/pipeline/robust.py
# 確認期間（事前登録 protocol.md のとおり。2026-12-04 に1回実行済み。作り直しても同じ結果になる）
python3 studies/13-rp010-1h-break-bias/pipeline/run.py --split confirm
python3 studies/13-rp010-1h-break-bias/pipeline/confirm.py
python3 studies/13-rp010-1h-break-bias/pipeline/detail.py
