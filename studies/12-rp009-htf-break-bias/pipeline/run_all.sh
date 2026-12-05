#!/usr/bin/env bash
# RP-009：1h の EQ（R6）ブレイクの直後と、ブレイクのない 1h 足の確定とで、同じ1分足の執行を比べる（探索期間のみ）。
# 1銘柄あたり約4〜8分（2コア）。中間ファイルは work/rp009/。
set -euo pipefail
cd "$(dirname "$0")/../../.."
for s in XAUUSD EURUSD SPXUSD; do
  python3 studies/12-rp009-htf-break-bias/pipeline/run.py --sym "$s"
done
rm -f studies/12-rp009-htf-break-bias/results/trials.csv
python3 studies/12-rp009-htf-break-bias/pipeline/analyze.py
