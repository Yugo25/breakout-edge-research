#!/usr/bin/env bash
# RP-006：探索期間の記述（約2分）。前向きテストは計画 §4.3 の条件を満たしてから --split forward --final で1回だけ。
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 pipelines/rp006/analyze.py
python3 pipelines/rp006/figure.py
