"""RP-001 手順1：AOIのブレイク事象を検出する（検出の第6版）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/detect_aoi.py [--check 50]
出力:   work/rp001/aoi_events.json
"""
import argparse
import json
import statistics as st
import sys
from collections import Counter

from common import EVENTS

from breakout.aoi import PARAMS_V6 as PARAMS, VERSION_V6 as VERSION, check_lookahead, detect_events  # RP-001 は第6版で固定
from breakout.data import load_bars


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", type=int, default=0, help="先読みの検査をする件数（0なら省略）")
    a = ap.parse_args()

    bars = load_bars()
    events, _, reactions = detect_events(bars, PARAMS)
    ex = [e for e in events if e["split"] == "explore"]
    print(f"検出の第{VERSION}版：反応 {len(reactions):,}件 / 事象 {len(events):,}件",
          dict(Counter(e["split"] for e in events)))
    print("探索期間の反応回数", dict(sorted(Counter(min(e["n_react"], 6) for e in ex).items())),
          "／連鎖の印", sum(e["chain"] for e in ex), "／接触の本数の中央値", st.median(e["n_touch"] for e in ex))
    EVENTS.write_text(json.dumps(dict(version=VERSION, params=PARAMS, events=events), ensure_ascii=False))
    if a.check:
        ng = check_lookahead(bars, events, a.check, PARAMS)
        print(f"先読みの検査：{min(a.check, len(events))}件中 不一致 {ng}件")
        sys.exit(1 if ng else 0)


if __name__ == "__main__":
    main()
