"""ブレイク判断のすり合わせ（RP-003 §5b）の出題を作る。乱数シード固定。

使い方:
    python3 tools/expert-review/make_break_round.py --round 1 [--per-bin 6] \\
        [--events work/rp003/events_k0.0.json] [--dir results/rp003/break_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（抜け幅などの数値は含めない）
    round<N>_key.csv     出題と事象の対応・抜け幅・形（判定が終わるまで見ない）

候補の足は、AOIを初めて終値で越えた足（brk = 0 で検出した事象）。抜け幅（終値 − 上端、ATR(14) 単位）の
5段階から同じ数ずつ選び、順番を混ぜる。探索期間のみ、--seen-from 以降と、前の回・AOI判定（段階0）で出題した足は除く。
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import load_bars  # noqa: E402
from breakout.features import bar_shape  # noqa: E402

PAD_BEFORE = 20
MIN_BARS = 80
BINS = [(0.0, 0.1), (0.1, 0.3), (0.3, 0.5), (0.5, 1.0), (1.0, 99.0)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--per-bin", type=int, default=6)
    ap.add_argument("--events", default=str(ROOT / "work/rp003/events_k0.0.json"))
    ap.add_argument("--dir", default=str(ROOT / "results/rp003/break_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    a = ap.parse_args()
    HERE = Path(a.dir)
    HERE.mkdir(parents=True, exist_ok=True)

    bars = load_bars()
    events = json.loads(Path(a.events).read_text())["events"]
    used = set()
    for f in list(HERE.glob("round*_key.csv")) + list((ROOT / "results/rp001/stage0_review").glob("round*_key.csv")):
        if f.parent == HERE and f.name == f"round{a.round}_key.csv":
            continue
        used |= {int(r["b"]) for r in csv.DictReader(open(f))}

    def pen(e):
        d = 1 if e["dir"] == "long" else -1
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        return (bars[e["b"]]["c"] - edge) * d / e["atr"]

    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < a.seen_from and e["b"] not in used]
    rnd = random.Random(20261106 + a.round)
    picked = []
    for lo, hi in BINS:
        cand = [e for e in pool if lo < pen(e) <= hi]
        picked += [(e, (lo, hi)) for e in rnd.sample(cand, a.per_bin)]
    rnd.shuffle(picked)

    items, keys = [], []
    for i, (e, (lo, hi)) in enumerate(picked, 1):
        qid = f"b{a.round}-q{i:02d}"
        b, d = e["b"], (1 if e["dir"] == "long" else -1)
        s = max(0, min(e["first_react"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[s:b + 1]
        items.append(dict(
            id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
            l=[x["l"] for x in win], c=[x["c"] for x in win],
            zone=[e["zone_bot"], e["zone_top"]], price=e["zone_price"],
            reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
            touches=[q - s for q in e.get("touch_bars", [])], side=d))
        prices = [r["price"] for r in e["reactions"]]
        outer = max(prices) if d == 1 else min(prices)
        shp = bar_shape(bars[b], d, e["atr"])
        keys.append(dict(id=qid, b=b, time_utc=e["time_utc"], dir=e["dir"], bin=f"{lo}-{hi}", pen_atr=round(pen(e), 4),
                         beyond_outer=int((bars[b]["c"] - outer) * d > 0), outer_gap_atr=round((bars[b]["c"] - outer) * d / e["atr"], 4),
                         v6_break=int(pen(e) > 0.1), wick_brk=round(shp["wick_brk"], 4), body_r=round(shp["body_r"], 4),
                         size=round(shp["size"], 4), n_react=e["n_react"], formation=e["formation"],
                         zone_top=e["zone_top"], zone_bot=e["zone_bot"], atr=round(e["atr"], 4)))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"ブレイク判定 第{a.round}回: {len(items)}件（候補 {len(pool)}件、5段階 × {a.per_bin}件）")


if __name__ == "__main__":
    main()
