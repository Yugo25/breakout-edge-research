#!/usr/bin/env bash
# RP-007：1h EQ ブレイクの続きを、条件ごとに数える（探索期間のみ）。
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 pipelines/rp007/run.py
