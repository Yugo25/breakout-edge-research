"""続伸する形のすり合わせ（RP-004 §4）の出題を作る。乱数シード固定。

使い方:
    python3 tools/expert-review/make_quality_round.py --round 1 [--events work/rp004/aoi_events.json] \\
        [--dir studies/04-rp004-break-quality/results/quality_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（形の数値・成果は含めない）
    round<N>_key.csv     出題と事象の対応・ブレイク足の形（判定が終わるまで見ない）

候補は第7版の事象のブレイク足。形がばらけるよう、層 W・S・T・L・M（RP-004 §4）から6件ずつ選ぶ。
探索期間のみ。--seen-from 以降と、これまでのAOI判定・ブレイク判定・この判定で出題した足は除く。

第2回（--design r2、RP-004 §4.1）は、規則の候補 R1・R2 の境目の前後から選び、候補の判定（pred_r1・pred_r2）を
対応表に書き込む（回答の前にコミットする）。
第4回（--design r4、RP-004 §4.4）は、第2・3回の足15件の再出題（repeat_of）と、新しい足15件（pred_r5・pred_r6）を混ぜる。
第3回（--design r3、RP-004 §4.2）は、規則の候補 R4（ヒゲ ÷ 抜け幅、実体の大きさ）の境目から選び、pred_r4 を書き込む。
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
from breakout.features import bar_shape, break_quality  # noqa: E402

PAD_BEFORE = 20
MIN_BARS = 80
SEEN_DIRS = ["studies/01-rp001-aoi-breakbar-sem/results/stage0_review", "studies/03-rp003-break-confirmation/results/break_review", "studies/04-rp004-break-quality/results/stage0_review"]
LAYERS = [("W", lambda f: f["wick_brk"] >= 0.35),
          ("S", lambda f: f["body_r"] < 0.40),
          ("T", lambda f: f["size"] < 0.8),
          ("L", lambda f: f["size"] >= 2.0),
          ("M", lambda f: True)]


SMALL = 0.4
DESIGNS = {
    "r2": [("A", lambda f: 0.38 <= f["wick_brk"] < 0.60, 8),
           ("B", lambda f: f["body_r"] < f["wick_brk"] < 0.50, 8),
           ("C", lambda f: 0.30 <= f["size"] < 0.60, 7),
           ("D", lambda f: 0.25 <= f["wick_brk"] <= f["body_r"] < 0.55 and f["wick_brk"] < 0.50 and f["size"] >= 0.6, 7)],
    "r3": [("E", lambda f: 1.4 <= f["ratio"] < 2.8, 10),
           ("F", lambda f: 0.12 <= f["body_atr"] < 0.30 and f["ratio"] < 1.4, 8),
           ("H", lambda f: f["ratio"] >= 2.8 or f["body_atr"] < 0.12, 6),
           ("G", lambda f: True, 6)],
}
DESIGNS["r4"] = [
    ("P", lambda f: 0.32 <= f["pen_mid"] < 0.5 and f["ratio"] < 2.0 and f["body_atr"] >= 0.25, 6),
    ("Q", lambda f: 1.4 <= f["ratio"] < 2.6 and f["pen_mid"] >= 0.5, 4),
    ("S", lambda f: 0.2 <= f["body_atr"] < 0.35 and f["ratio"] < 2.0 and f["pen_mid"] >= 0.5, 3),
    ("G", lambda f: True, 2)]
DESIGNS["final"] = [("X", lambda f: rule_r4(f) == 1, 25), ("Y", lambda f: rule_r4(f) == 0, 25)]   # RP-004 §4.6
DESIGNS["score"] = [("L", lambda f: f["score"] < 0.15, 8), ("M1", lambda f: 0.15 <= f["score"] < 0.30, 7),
                    ("M2", lambda f: 0.30 <= f["score"] < 0.50, 7), ("H", lambda f: f["score"] >= 0.50, 8)]   # RP-004 §4.8
REPEAT = dict(ok=5, ng=6, maybe=4)          # 再出題：前回の答えごとの件数
OTHER_IDS = {"k2-q20", "k2-q24", "k2-q26", "k2-q27", "k2-q28"}
OTHER_TAGS = ("AOIそのものに違和感", "ブレイクはもっと前の足")
RATIO, BODY_ATR = 2.0, 0.2


def rule_r5(f):
    """R5：「続伸しない形」なら1。比 ≥ 2.0、または 実体 < 0.25×ATR。"""
    return int(f["ratio"] >= 2.0 or f["body_atr"] < 0.25)


def rule_r6(f):
    """R6：R5、または AOIの価格からの抜け幅 < 0.5×ATR。"""
    return int(rule_r5(f) or f["pen_mid"] < 0.5)


def rule_r4(f):
    """規則の候補 R4：「続伸しない形」なら1。ブレイク方向のヒゲ（ATR）≥ 2 ×（終値 − AOIの価格）（ATR）、または 実体 < 0.2×ATR。"""
    return int(f["ratio"] >= RATIO or f["body_atr"] < BODY_ATR)


def rule_r1(f):
    """規則の候補 R1：「続伸しない形」なら1。ブレイク方向のヒゲ ＞ 実体、または 値幅 < 0.4×ATR。"""
    return int(f["wick_brk"] > f["body_r"] or f["size"] < SMALL)


def rule_r2(f):
    """規則の候補 R2：「続伸しない形」なら1。ブレイク方向のヒゲ ≥ 0.5、または 値幅 < 0.4×ATR。"""
    return int(f["wick_brk"] >= 0.5 or f["size"] < SMALL)


def layer(f):
    return next(name for name, cond in LAYERS if cond(f))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--per-layer", type=int, default=6)
    ap.add_argument("--events", default=str(ROOT / "work/rp004/aoi_events.json"))
    ap.add_argument("--dir", default=str(ROOT / "studies/04-rp004-break-quality/results/quality_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--design", choices=["layers", *DESIGNS], default="layers")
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
        f = bar_shape(bars[e["b"]], d, e["atr"])
        if f is not None:
            f["pen_mid"] = (bars[e["b"]]["c"] - e["zone_price"]) * d / e["atr"]
            f["body_atr"] = f["body_r"] * f["size"]
            f["ratio"] = f["wick_brk"] * f["size"] / f["pen_mid"]      # ブレイク方向のヒゲ ÷ AOIの価格からの抜け幅
            f["score"] = break_quality(bars[e["b"]], d, e["atr"], e["zone_price"])["score"]
        return f

    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < a.seen_from
            and e["b"] not in used and shape(e) is not None]
    rnd = random.Random(a.seed if a.seed is not None else 20261110 + a.round)
    picked = []
    if a.design == "layers":
        for name, _ in LAYERS:
            cand = [e for e in pool if layer(shape(e)) == name]
            print(f"  層 {name}: 候補 {len(cand)}件 → {a.per_layer}件")
            picked += [(e, name) for e in rnd.sample(cand, a.per_layer)]
    else:
        taken = set()
        for name, cond, n in DESIGNS[a.design]:
            cand = [e for e in pool if e["b"] not in taken and cond(shape(e))]
            print(f"  層 {name}: 候補 {len(cand)}件 → {n}件")
            for e in rnd.sample(cand, n):
                taken.add(e["b"])
                picked.append((e, name))
    repeats = []
    if a.design == "r4":
        old = []
        for r in (2, 3):
            ans = {x["id"]: x for x in csv.DictReader(open(HERE / f"round{r}_answers.csv"))}
            its = {x["id"]: x for x in json.loads((HERE / f"round{r}_items.json").read_text())}
            for k in csv.DictReader(open(HERE / f"round{r}_key.csv")):
                x = ans[k["id"]]
                if k["id"] in OTHER_IDS or any(t in x["tags"] for t in OTHER_TAGS):
                    continue
                old.append((k, its[k["id"]], x["verdict"]))
        for v, n in REPEAT.items():
            cand = [o for o in old if o[2] == v]
            print(f"  再出題（前回 {v}）: 候補 {len(cand)}件 → {n}件")
            repeats += rnd.sample(cand, n)
    order = [("new", x) for x in picked] + [("rep", x) for x in repeats]
    rnd.shuffle(order)

    items, keys = [], []
    for i, (kind, obj) in enumerate(order, 1):
        if kind == "rep":
            k, it, _ = obj
            qid = f"k{a.round}-q{i:02d}"
            items.append(dict(it, id=qid))
            keys.append(dict(id=qid, b=int(k["b"]), time_utc=k["time_utc"], dir=k["dir"], layer="R", repeat_of=k["id"],
                             **{c: k[c] for c in ("wick_brk", "wick_opp", "body_r", "size", "body_atr", "against",
                                                  "pen_mid", "pen_edge", "n_react", "formation", "atr")}))
            continue
        e, name = obj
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
                         size=round(f["size"], 4), pred_r1=rule_r1(f), pred_r2=rule_r2(f), pred_r4=rule_r4(f), pred_r5=rule_r5(f), pred_r6=rule_r6(f), score=round(f["score"], 4), ratio=round(f["ratio"], 4), body_atr=round(f["body_atr"], 4), against=f["against"],
                         pen_mid=round((bars[b]["c"] - e["zone_price"]) * d / e["atr"], 4),
                         pen_edge=round((bars[b]["c"] - edge) * d / e["atr"], 4),
                         n_react=e["n_react"], formation=e["formation"], atr=round(e["atr"], 4)))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        cols = list(dict.fromkeys(c for k in keys for c in k))
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(keys)
    print(f"第{a.round}回: {len(items)}件（候補 {len(pool)}件）")


if __name__ == "__main__":
    main()
