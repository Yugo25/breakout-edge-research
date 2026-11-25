#!/usr/bin/env bash
# RP-005（ブレイク後の値動きの軌道の LGM）をデータから順に実行する。
# 先に studies/06-aoi-v8-detection/results/v86_test/trades.csv.gz があること（第8.6版の候補の執行の結果。python3 studies/06-aoi-v8-detection/pipeline/v86_test.py で作り直せる）。
set -euo pipefail
cd "$(dirname "$0")"
python3 build_table.py               # 事象・ランダム・ただの高値の表 → work/rp005/table.csv（約40秒）
python3 stage1_unconditional.py      # 段階1：無条件の LGM → studies/07-rp005-post-break-trajectory/results/stage1.out・csv（約9分）
python3 stage1b_expansion_control.py # 段階1b：値幅の上乗せはブレイク足で説明できるか → studies/07-rp005-post-break-trajectory/results/stage1b.out
python3 stage2_measurement.py        # 段階2：AOI・ブレイク足の 1因子 CFA → studies/07-rp005-post-break-trajectory/results/stage2.out
python3 stage34_conditional.py       # 段階3・4：条件つきの LGM と評価期間の予測 → studies/07-rp005-post-break-trajectory/results/stage34.out・csv
python3 figure.py                    # 図 → studies/07-rp005-post-break-trajectory/results/rp005.png
