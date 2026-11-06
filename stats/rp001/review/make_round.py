"""AOI判定（検証プロトコル §4 段階0）の出題を作る。乱数シード固定。

使い方: python3 stats/rp001/review/make_round.py --round 1 [--n 30]
出力:
    round<N>_items.json  ページに埋め込むチャートのデータ（特徴量や結果につながる情報は含めない）
    round<N>_key.csv     出題と事象の対応・特徴量（判定が終わるまで見ない）

出題は探索期間の事象から選ぶ。2026-09-01 以降は実トレードの分析ですでに見ているので除く。
前の回で出題した事象は選ばない。
"""
import argparse
import csv
import datetime as dt
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "stats"))
from build_events import load  # noqa: E402

SEEN_FROM = "2026-09-01"
PAD_BEFORE = 20     # 最初の反応より前に見せる本数（AOIができる前の値動きも見せる）
MIN_BARS = 80       # チャートに見せる最少の本数


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--n", type=int, default=30)
    a = ap.parse_args()

    bars = load(ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json")
    events = json.loads((ROOT / "stats/rp001/aoi_events.json").read_text())["events"]
    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < SEEN_FROM]

    used = set()
    for f in HERE.glob("round*_key.csv"):
        if f.name != f"round{a.round}_key.csv":
            used |= {int(r["b"]) for r in csv.DictReader(open(f))}
    pool = [e for e in pool if e["b"] not in used]

    rnd = random.Random(20261105 + a.round)
    picked = rnd.sample(pool, a.n)

    items, keys = [], []
    for i, e in enumerate(picked, 1):
        qid = f"r{a.round}-q{i:02d}"
        b = e["b"]
        s = max(0, min(e["first_react"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[s:b + 1]
        items.append(dict(
            id=qid,
            t=[x["t"] for x in win],
            o=[x["o"] for x in win], h=[x["h"] for x in win],
            l=[x["l"] for x in win], c=[x["c"] for x in win],
            zone=[e["zone_bot"], e["zone_top"]], price=e["zone_price"],
            reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
            touches=[q - s for q in e.get("touch_bars", [])], side=1 if e["dir"] == "long" else -1,
        ))
        keys.append(dict(id=qid, b=b, time_utc=e["time_utc"], dir=e["dir"], n_react=e["n_react"],
                         density_atr=round(e["density_atr"], 4), formation=e["formation"],
                         zone_price=e["zone_price"], zone_top=e["zone_top"], zone_bot=e["zone_bot"],
                         chain=e.get("chain", False), n_touch=e.get("n_touch"),
                         stronger_above=e.get("stronger_above")))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"第{a.round}回: {len(items)}件（候補 {len(pool)}件）")


if __name__ == "__main__":
    main()
