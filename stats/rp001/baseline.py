"""RP-001 段階1：AOIのブレイクを、条件をそろえたランダムな足と比べるための基準を作る（探索期間のみ）。

各事象について、探索期間の足のうち
  - 同じ年・同じ時刻（UTCの時）・同じ向き
  - リスク幅（R ÷ ATR）が事象の ±20% 以内
の足をランダムに5本選び、その足をブレイク足とみなして同じ売買ルール（その足の安値の外に SL）で成果を計算する。

使い方: python3 stats/rp001/baseline.py      # → stats/rp001/baseline_table.csv
"""
import csv
import datetime as dt
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "stats"))
sys.path.insert(0, str(HERE))
from build_events import atr_series, load  # noqa: E402
from detect_aoi import split_of  # noqa: E402
from outcomes import trade_for  # noqa: E402

K = 5
RISK_TOL = 0.20
SPREAD = 0.35
SL_EXTRA_ATR = 0.05
HORIZON = 20
SEED = 20261105


def risk_atr(x, d, A):
    if d == 1:
        return ((x["c"] + SPREAD) - (x["l"] - SPREAD - SL_EXTRA_ATR * A)) / A
    return ((x["h"] + SPREAD + SL_EXTRA_ATR * A) - x["c"]) / A


def main():
    bars = load(ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json")
    atr = atr_series(bars, 14)
    events = list(csv.DictReader(open(HERE / "events_table.csv")))
    events = [e for e in events if e["split"] == "explore"]

    pool = defaultdict(list)          # (年, 時, 向き) → [(足, リスク幅)]
    for i in range(15, len(bars) - HORIZON):
        A = atr[i - 1]
        if not A or split_of(bars, i, HORIZON) != "explore":
            continue
        t = dt.datetime.fromtimestamp(bars[i]["t"], dt.timezone.utc)
        for d in (1, -1):
            pool[(t.year, t.hour, d)].append((i, risk_atr(bars[i], d, A)))

    rnd = random.Random(SEED)
    rows, short = [], 0
    for e in events:
        b, d = int(e["b"]), (1 if e["dir"] == "long" else -1)
        t = dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc)
        r0 = float(e["risk_atr_035"])
        cand = [i for i, r in pool[(t.year, t.hour, d)] if i != b and abs(r - r0) <= RISK_TOL * r0]
        if len(cand) < K:
            short += 1
        for i in rnd.sample(cand, min(K, len(cand))):
            o = trade_for(bars, i, d, atr[i - 1], SPREAD, SL_EXTRA_ATR, HORIZON)
            rows.append(dict(event_b=b, date=e["date"], dir=e["dir"], session=e["session"], chain=e["chain"],
                             rand_b=i, risk_atr=o["risk_atr"], hit1R=o["hit1R"],
                             hit2R_given_1R=o["hit2R"] if o["hit1R"] else None,
                             net_tp1=o["net_tp1"], net_tp2=o["net_tp2"]))
    with open(HERE / "baseline_table.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"ランダムな足 {len(rows)}本（事象 {len(events)}件。候補が{K}本に満たなかった事象 {short}件）")


if __name__ == "__main__":
    main()
