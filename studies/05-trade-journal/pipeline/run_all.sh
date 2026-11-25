#!/bin/bash
# 実トレード記録の分析を最初から作り直す。xau_shape.py は RP-004 の事象（work/rp004/aoi_events.json）を使う。
set -e
cd "$(dirname "$0")"
[ -f ../../../work/rp004/aoi_events.json ] || (cd ../../04-rp004-break-quality/pipeline && python3 stage0_detect.py)
python3 journal_trades.py
python3 mech_5m.py
python3 xau_shape.py
python3 figure.py
