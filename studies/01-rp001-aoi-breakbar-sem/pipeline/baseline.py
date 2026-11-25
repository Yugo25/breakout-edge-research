"""RP-001 手順3：条件をそろえたランダムな足の成果を計算する（探索期間のみ）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/baseline.py
出力:   work/rp001/baseline_table.csv
"""
import csv

from common import BASELINE, HORIZON, MAIN_SPREAD, SEED, SL_EXTRA_ATR, TABLE

from breakout.baseline import K, build_pool, matched_random
from breakout.data import atr_series, load_bars


def main():
    bars = load_bars()
    atr = atr_series(bars, 14)
    events = [dict(e, risk_atr=e["risk_atr_035"]) for e in csv.DictReader(open(TABLE)) if e["split"] == "explore"]
    pool = build_pool(bars, atr, "explore", HORIZON, MAIN_SPREAD, SL_EXTRA_ATR)
    rand, short = matched_random(bars, atr, events, pool, MAIN_SPREAD, SL_EXTRA_ATR, HORIZON, SEED)
    info = {int(e["b"]): e for e in events}
    rows = []
    for r in rand:
        e = info[r["event_b"]]
        rows.append(dict(event_b=r["event_b"], date=e["date"], dir=e["dir"], session=e["session"], chain=e["chain"],
                         rand_b=r["rand_b"], risk_atr=r["risk_atr"], hit1R=r["hit1R"],
                         hit2R_given_1R=r["hit2R"] if r["hit1R"] else None,
                         net_tp1=r["net_tp1"], net_tp2=r["net_tp2"]))
    with open(BASELINE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"ランダムな足 {len(rows)}本（事象 {len(events)}件。候補が{K}本に満たなかった事象 {short}件）")


if __name__ == "__main__":
    main()
