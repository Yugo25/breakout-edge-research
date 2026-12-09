#!/usr/bin/env bash
# RP-013：確定の時点で線の外の注文がどれだけ残っているか（探索期間のみ）。
# 先に RP-010・RP-011 の run.py（探索期間の足×向きと Z）が要る。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp010/bars_XAUUSD.csv.gz ] || python3 studies/13-rp010-1h-break-bias/pipeline/run.py
[ -f work/rp011/z_XAUUSD.csv.gz ] || python3 studies/14-rp011-short-horizon-bias/pipeline/run.py
python3 studies/16-rp013-remaining-fuel/pipeline/run.py
rm -f studies/16-rp013-remaining-fuel/results/trials.csv
python3 studies/16-rp013-remaining-fuel/pipeline/analyze.py
