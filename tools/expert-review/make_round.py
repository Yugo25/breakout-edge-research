"""専門家による判定（検証プロトコル §4 段階0）の出題を作る。乱数シード固定。

使い方:
    python3 tools/expert-review/make_round.py --round 6 [--n 30] \
        [--events work/rp001/aoi_events.json] [--dir studies/01-rp001-aoi-breakbar-sem/results/stage0_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（特徴量や成果につながる情報は含めない）
    round<N>_key.csv     出題と事象の対応・特徴量（判定が終わるまで見ない）

出題は探索期間の事象から選ぶ。--seen-from 以降（実トレードの分析ですでに見た期間）は除く。
同じフォルダの前の回で出題した事象は選ばない（--exclude で別のフォルダの出題も除ける）。
手順の全体は docs/algorithms/validation-methods.md §2。

--strata v7（RP-004 段階0）：第6版の事象（--v6-events）と比べて、D（遅れて確定）15・N（第6版にない帯）15・
U（変わらない）20 件を選ぶ。
"""
import argparse
import csv
import datetime as dt
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import load_bars  # noqa: E402

PAD_BEFORE = 20     # 最初の反応より前に見せる本数（AOIができる前の値動きも見せる）
MIN_BARS = 80       # チャートに見せる最少の本数


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--events", default=str(ROOT / "work/rp001/aoi_events.json"))
    ap.add_argument("--dir", default=str(ROOT / "studies/01-rp001-aoi-breakbar-sem/results/stage0_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    ap.add_argument("--exclude", nargs="*", default=[], help="出題済みの足を除くフォルダ（round*_key.csv）")
    ap.add_argument("--strata", choices=["v7"], default=None)
    ap.add_argument("--v6-events", default=str(ROOT / "work/rp001/aoi_events.json"))
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    HERE = Path(a.dir)
    HERE.mkdir(parents=True, exist_ok=True)

    bars = load_bars()
    events = json.loads(Path(a.events).read_text())["events"]
    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < a.seen_from]

    used = set()
    for f in HERE.glob("round*_key.csv"):
        if f.name != f"round{a.round}_key.csv":
            used |= {int(r["b"]) for r in csv.DictReader(open(f))}
    for d in a.exclude:
        for f in Path(d).glob("round*_key.csv"):
            used |= {int(r["b"]) for r in csv.DictReader(open(f))}
    pool = [e for e in pool if e["b"] not in used]

    rnd = random.Random(a.seed if a.seed is not None else 20261105 + a.round)
    stratum = {}
    if a.strata == "v7":
        v6 = json.loads(Path(a.v6_events).read_text())["events"]
        z6 = {(e["dir"], e["zone_top"], e["zone_bot"]): e["b"] for e in v6}

        def layer(e):
            k = (e["dir"], e["zone_top"], e["zone_bot"])
            if k not in z6:
                return "N"
            return "U" if z6[k] == e["b"] else ("D" if z6[k] < e["b"] else "X")
        picked = []
        for name, n in [("D", 15), ("N", 15), ("U", 20)]:
            cand = [e for e in pool if layer(e) == name]
            print(f"  層 {name}: 候補 {len(cand)}件 → {n}件")
            for e in rnd.sample(cand, n):
                stratum[e["b"]] = name
                picked.append(e)
        rnd.shuffle(picked)
        print("  探索期間の構成: " + ", ".join(f"{x} {sum(layer(e) == x for e in events if e['split'] == 'explore')}"
                                         for x in "DNUX"))
    else:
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
                         stronger_above=e.get("stronger_above"), **({"stratum": stratum[b]} if stratum else {})))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"第{a.round}回: {len(items)}件（候補 {len(pool)}件）")


if __name__ == "__main__":
    main()
