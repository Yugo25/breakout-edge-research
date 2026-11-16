#!/usr/bin/env bash
# 手法 v1：手動の事例との突き合わせと、探索期間の集計（5分足の近似）。1分足のデータを data/ohlcv-1m-dukascopy/ に置いたら --tf 1m で。
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 pipelines/method_v1/check_cases.py
python3 pipelines/method_v1/run.py --tf 5m
