#!/usr/bin/env bash
# RP-004（ブレイクの形）をデータから順に実行する。先に bash pipelines/rp001/run_all.sh を実行しておくこと（第6版との対応に使う）。
set -euo pipefail
cd "$(dirname "$0")"
python3 stage0_detect.py --check 50   # 第7版の事象・先読みの点検・件数 → work/rp004/aoi_events.json、results/rp004/stage0_detect.out
