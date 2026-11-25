#!/usr/bin/env bash
# 手法 v1：手動の事例との突き合わせと、探索期間の集計。
#   - 1分足：XAUUSD・EURUSD（2025-01〜2026-10）と日経（2026年）。探索期間ぶんだけ集計
#   - 5分足：XAUUSD・EURUSD の 2015 年から。粗い近似（手法の成績とはしない）
# 実行のたびに studies/09-eq-break-method/results/trials.csv に1行ずつ追記される（試した設定の記録）。
set -euo pipefail
cd "$(dirname "$0")/../../.."
python3 studies/09-eq-break-method/pipeline/check_cases.py
python3 studies/09-eq-break-method/pipeline/check_nikkei.py
python3 studies/09-eq-break-method/pipeline/check_gold_may.py
python3 studies/09-eq-break-method/pipeline/check_eur_may.py
python3 studies/09-eq-break-method/pipeline/check_eur_v15.py
python3 studies/09-eq-break-method/pipeline/run.py --tf 1m
python3 studies/09-eq-break-method/pipeline/run.py --tf 1m --sym JPNIDXJPY
python3 studies/09-eq-break-method/pipeline/run.py --tf 5m
# 第1.5版との比較（第1.6版の規則を切り、1分足の間隔を 2分に戻した設定を trials/v15 に作り、同じ形で並べる）
python3 studies/09-eq-break-method/pipeline/trial.py --name v15 --set eq.cross=false --set exec.sep_min=2 --set exec.tp_near_struct=false
python3 studies/09-eq-break-method/pipeline/compare_versions.py --a studies/09-eq-break-method/results/trials/v15 --b studies/09-eq-break-method/results --la v1.5 --lb v1.7 --name v15_v17
# 第1.6版との比較（TP の上限にする山の扱い（第1.7版）を切った設定を trials/v16 に作る）
python3 studies/09-eq-break-method/pipeline/trial.py --name v16 --set exec.tp_near_struct=false
python3 studies/09-eq-break-method/pipeline/compare_versions.py --a studies/09-eq-break-method/results/trials/v16 --b studies/09-eq-break-method/results --la v1.6 --lb v1.7 --name v16_v17
python3 studies/09-eq-break-method/pipeline/by_period.py
python3 studies/09-eq-break-method/pipeline/by_period.py --trades studies/09-eq-break-method/results/trials/v15/trades_1m.csv --name by_period_1m_v15
python3 studies/09-eq-break-method/pipeline/by_period.py --trades studies/09-eq-break-method/results/trials/v16/trades_1m.csv --name by_period_1m_v16
python3 studies/09-eq-break-method/pipeline/version_eras.py
