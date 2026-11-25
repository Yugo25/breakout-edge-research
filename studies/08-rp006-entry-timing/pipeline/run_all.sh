#!/usr/bin/env bash
# RP-006：探索期間の記述（約2分）。前向きテストは計画 §4.3 の条件を満たしてから --split forward --final で1回だけ。
set -euo pipefail
cd "$(dirname "$0")/../../.."
python3 studies/08-rp006-entry-timing/pipeline/analyze.py
python3 studies/08-rp006-entry-timing/pipeline/figure.py
