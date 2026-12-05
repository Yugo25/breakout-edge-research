#!/usr/bin/env bash
# RP-011：R6 の 1h の確定ブレイクのあと2時間、1分足の規模の偏り（探索期間のみ）。
# 先に RP-010 の run.py（探索期間の足×向き）が要る。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp010/bars_XAUUSD.csv.gz ] || python3 studies/13-rp010-1h-break-bias/pipeline/run.py
python3 studies/14-rp011-short-horizon-bias/pipeline/run.py
rm -f studies/14-rp011-short-horizon-bias/results/trials.csv
python3 studies/14-rp011-short-horizon-bias/pipeline/analyze.py
