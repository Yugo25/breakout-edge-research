#!/usr/bin/env bash
# RP-015：強い足・浅い越えで確定直後に入る取引（探索期間のみ）。先に RP-010・011・013・014 の run.py が要る。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
[ -f work/rp014/features.csv.gz ] || bash studies/17-rp014-relative-overshoot/pipeline/run_all.sh
python3 studies/18-rp015-close-entry-trades/pipeline/run.py
rm -f studies/18-rp015-close-entry-trades/results/trials.csv
python3 studies/18-rp015-close-entry-trades/pipeline/analyze.py
# 追記 v0.2：群 G に1分足の執行（eq17・r6m）。RP-009 の T の取引が要る（1銘柄あたり数十秒）
for s in XAUUSD EURUSD SPXUSD; do
  [ -f work/rp009/events_${s}_T.csv.gz ] || python3 studies/12-rp009-htf-break-bias/pipeline/run.py --sym "$s" --only-t
done
python3 studies/18-rp015-close-entry-trades/pipeline/analyze_eq17.py
# 追記 v0.3：群 G に手法 v1.7 の1分足のきっかけ（v17）と v2.1（v21）。1銘柄あたり数十秒
for s in XAUUSD EURUSD SPXUSD; do
  python3 studies/18-rp015-close-entry-trades/pipeline/run_exec_v17.py --sym "$s"
done
python3 studies/18-rp015-close-entry-trades/pipeline/analyze_exec_v17.py
