#!/usr/bin/env bash
# RP-016：線での反応に入った注文の量（探索期間のみ）。
# 先に RP-010・011・013・014 の run.py が要る。約2分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp010/bars_XAUUSD.csv.gz ] || python3 studies/13-rp010-1h-break-bias/pipeline/run.py
[ -f work/rp011/z_XAUUSD.csv.gz ] || python3 studies/14-rp011-short-horizon-bias/pipeline/run.py
[ -f work/rp013/features.csv.gz ] || python3 studies/16-rp013-remaining-fuel/pipeline/run.py
[ -f work/rp014/features.csv.gz ] || python3 studies/17-rp014-relative-overshoot/pipeline/run.py
python3 studies/19-rp016-reaction-band/pipeline/run.py
rm -f studies/19-rp016-reaction-band/results/trials.csv
python3 studies/19-rp016-reaction-band/pipeline/analyze.py
