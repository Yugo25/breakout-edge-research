"""続伸する形のすり合わせ（RP-004 §4）の出題を作る。乱数シード固定。

使い方:
    python3 tools/expert-review/make_quality_round.py --round 1 [--events work/rp004/aoi_events.json] \\
        [--dir results/rp004/quality_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（形の数値・成果は含めない）
    round<N>_key.csv     出題と事象の対応・ブレイク足の形（判定が終わるまで見ない）

候補は第7版の事象のブレイク足。形がばらけるよう、層 W・S・T・L・M（RP-004 §4）から6件ずつ選ぶ。
探索期間のみ。--seen-from 以降と、これまでのAOI判定・ブレイク判定・この判定で出題した足は除く。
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
SEEN_DIRS = ["results/rp001/stage0_review", "results/rp003/break_review", "results/rp004/stage0_review"]
LAYERS = [("W", lambda f: f["wick_brk"] >= 0.35),
          ("S", lambda f: f["body_r"] < 0.40),
          ("T", lambda f: f["size"] < 0.8),
          ("L", lambda f: f["size"] >= 2.0),
          ("M", lambda f: True)]


def layer(f):
    return next(name for name, cond in LAYERS if cond(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--per-layer", type=int, default=6)
    ap.add_argument("--events", default=str(ROOT / "work/rp004/aoi_events.json"))
    ap.add_argument("--dir", default=str(ROOT / "results/rp004/quality_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    HERE = Path(a.dir)
    HERE.mkdir(parents=True, exist_ok=True)

    bars = load_bars()
    events = json.loads(Path(a.events).read_text())["events"]
    used = set()
    for d in [HERE, *(ROOT / x for x in SEEN_DIRS)]:
        for f in Path(d).glob("round*_key.csv"):
            if not (Path(d) == HERE and f.name == f"round{a.round}_key.csv"):
                used |= {int(r["b"]) for r in csv.DictReader(open(f))}

    def shape(e):
        d = 1 if e["dir"] == "long" else -1
        return bar_shape(bars[e["b"]], d, e["atr"])

    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < a.seen_from
            and e["b"] not in used and shape(e) is not None]
    rnd = random.Random(a.seed if a.seed is not None else 20261110 + a.round)
    picked = []
    for name, _ in LAYERS:
        cand = [e for e in pool if layer(shape(e)) == name]
        print(f"  層 {name}: 候補 {len(cand)}件 → {a.per_layer}件")
        picked += [(e, name) for e in rnd.sample(cand, a.per_layer)]
    rnd.shuffle(picked)

    items, keys = [], []
    for i, (e, name) in enumerate(picked, 1):
        qid = f"k{a.round}-q{i:02d}"
        b, d = e["b"], (1 if e["dir"] == "long" else -1)
        s = max(0, min(e["first_react"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[s:b + 1]
        items.append(dict(
            id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
            l=[x["l"] for x in win], c=[x["c"] for x in win],
            zone=[e["zone_bot"], e["zone_top"]], price=e["zone_price"],
            reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
            touches=[q - s for q in e.get("touch_bars", [])], side=d))
        f = shape(e)
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        keys.append(dict(id=qid, b=b, time_utc=e["time_utc"], dir=e["dir"], layer=name,
                         wick_brk=round(f["wick_brk"], 4), wick_opp=round(f["wick_opp"], 4), body_r=round(f["body_r"], 4),
                         size=round(f["size"], 4), body_atr=round(f["body_r"] * f["size"], 4), against=f["against"],
                         pen_mid=round((bars[b]["c"] - e["zone_price"]) * d / e["atr"], 4),
                         pen_edge=round((bars[b]["c"] - edge) * d / e["atr"], 4),
                         n_react=e["n_react"], formation=e["formation"], atr=round(e["atr"], 4)))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"第{a.round}回: {len(items)}件（候補 {len(pool)}件）")


if __name__ == "__main__":
    main()
