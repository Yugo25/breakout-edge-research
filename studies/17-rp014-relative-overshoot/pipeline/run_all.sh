#!/usr/bin/env bash
# RP-014：強いブレイク足の、EQ の規模に比べた越え（探索期間のみ）。
# 先に RP-010・011・013 の run.py が要る。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp010/bars_XAUUSD.csv.gz ] || python3 studies/13-rp010-1h-break-bias/pipeline/run.py
[ -f work/rp011/z_XAUUSD.csv.gz ] || python3 studies/14-rp011-short-horizon-bias/pipeline/run.py
[ -f work/rp013/features.csv.gz ] || python3 studies/16-rp013-remaining-fuel/pipeline/run.py
python3 studies/17-rp014-relative-overshoot/pipeline/run.py
rm -f studies/17-rp014-relative-overshoot/results/trials.csv
python3 studies/17-rp014-relative-overshoot/pipeline/analyze.py
