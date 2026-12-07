#!/usr/bin/env bash
# RP-012：EQ の刈り取りの確定から逆向きに動きやすいか（探索期間のみ）。約1分。
set -euo pipefail
cd "$(dirname "$0")/../../.."
python3 studies/15-rp012-sweep-reversal/pipeline/run.py
python3 studies/15-rp012-sweep-reversal/pipeline/analyze.py
python3 studies/15-rp012-sweep-reversal/pipeline/posthoc_wick.py
