#!/usr/bin/env bash
# RP-015：強い足・浅い越えで確定直後に入る取引（探索期間のみ）。先に RP-010・011・013・014 の run.py が要る。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp014/features.csv.gz ] || bash studies/17-rp014-relative-overshoot/pipeline/run_all.sh
python3 studies/18-rp015-close-entry-trades/pipeline/run.py
rm -f studies/18-rp015-close-entry-trades/results/trials.csv
python3 studies/18-rp015-close-entry-trades/pipeline/analyze.py
