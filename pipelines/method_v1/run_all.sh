#!/usr/bin/env bash
# 手法 v1：手動の事例との突き合わせと、探索期間の集計。
#   - XAUUSD・EURUSD は5分足しかないので近似（手法の成績とはしない）
#   - 日経（JPNIDXJPY）は1分足がある（2026年。探索期間ぶんだけ集計）
# 実行のたびに results/method-v1/trials.csv に1行ずつ追記される（試した設定の記録）。
set -euo pipefail
cd "$(dirname "$0")/../.."
python3 pipelines/method_v1/check_cases.py
python3 pipelines/method_v1/check_nikkei.py
python3 pipelines/method_v1/run.py --tf 1m --sym JPNIDXJPY
python3 pipelines/method_v1/run.py --tf 5m
