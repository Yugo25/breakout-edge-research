"""ブレイク判断のすり合わせ（RP-003 §5b）の出題を作る。乱数シード固定。

使い方:
    python3 tools/expert-review/make_break_round.py --round 1 [--per-bin 6] [--design bins|r2|final] \\
        [--events work/rp003/events_k0.0.json] [--dir studies/03-rp003-break-confirmation/results/break_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（抜け幅などの数値は含めない）
    round<N>_key.csv     出題と事象の対応・抜け幅・形（判定が終わるまで見ない）

候補の足は、AOIを初めて終値で越えた足（brk = 0 で検出した事象）。抜け幅（終値 − 上端、ATR(14) 単位）の
5段階から同じ数ずつ選び、順番を混ぜる。探索期間のみ、--seen-from 以降と、前の回・AOI判定（段階0）で出題した足は除く。

最終確認（--design final、RP-003 §5b.4）では、「まだ」の層（N1・N2）を brk = 0 の事象から、「ブレイク」の層（Y1〜Y3）を
規則（PARAMS_BREAK_V1）で検出した事象（--events-v1）から選び、規則の判定 pred_v1b を対応表に書き込む。
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.features import bar_shape  # noqa: E402

PAD_BEFORE = 20
MIN_BARS = 80
BINS = [(0.0, 0.1), (0.1, 0.3), (0.3, 0.5), (0.5, 1.0), (1.0, 99.0)]

# 第2回の出題の層（RP-003 §5b）。pen_mid は AOIの価格から測った抜け幅、wick はブレイク方向のヒゲ比率、
# outer はヒゲの外側を越えたか。各層の件数も決めておく。
DESIGNS = {
    "r2": [("A", lambda x: 0.2 < x["pen_mid"] <= 0.35 and x["wick"] < 0.35, 8),
           ("B", lambda x: 0.35 < x["pen_mid"] <= 0.6 and x["wick"] < 0.35 and x["outer"], 6),
           ("C", lambda x: x["pen_mid"] > 0.35 and 0.35 <= x["wick"] < 0.55, 8),
           ("D", lambda x: x["pen_mid"] > 0.35 and x["wick"] < 0.35 and not x["outer"], 8)],
}


def rule_v1(x):
    """第1回の後に選んだ候補の規則：AOIの価格から 0.35×ATR 以上抜けて引け、ブレイク方向のヒゲ < 0.5。"""
    return int(x["pen_mid"] >= 0.35 and x["wick"] < 0.5)


PEN_V1B = 0.32
FINAL = [("N1", "k0", lambda x: x["pen_mid"] < 0.20, 8),
         ("N2", "k0", lambda x: 0.20 <= x["pen_mid"] < PEN_V1B, 12),
         ("Y1", "v1", lambda x: PEN_V1B <= x["pen_mid"] < 0.45 and not x["early"], 10),
         ("Y2", "v1", lambda x: x["pen_mid"] >= 0.45 and not x["early"], 10),
         ("Y3", "v1", lambda x: x["early"], 10)]


def rule_v1b(x):
    """最終確認する規則（AOI検出 §5.2）：終値が端を越え、かつ AOIの価格から 0.32×ATR 以上。"""
    return int(x["pen"] > 0 and x["pen_mid"] >= PEN_V1B)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    ap.add_argument("--per-bin", type=int, default=6)
    ap.add_argument("--events", default=str(ROOT / "work/rp003/events_k0.0.json"))
    ap.add_argument("--dir", default=str(ROOT / "studies/03-rp003-break-confirmation/results/break_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    ap.add_argument("--design", choices=["bins", "final", *DESIGNS], default="bins")
    ap.add_argument("--events-v1", default=str(ROOT / "work/rp003/events_break_v1.json"))
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()
    HERE = Path(a.dir)
    HERE.mkdir(parents=True, exist_ok=True)

    bars = load_bars()
    atr_all = atr_series(bars, 14)
    events = json.loads(Path(a.events).read_text())["events"]
    used = set()
    for f in list(HERE.glob("round*_key.csv")) + list((ROOT / "studies/01-rp001-aoi-breakbar-sem/results/stage0_review").glob("round*_key.csv")):
        if f.parent == HERE and f.name == f"round{a.round}_key.csv":
            continue
        used |= {int(r["b"]) for r in csv.DictReader(open(f))}

    def pen(e):
        d = 1 if e["dir"] == "long" else -1
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        return (bars[e["b"]]["c"] - edge) * d / e["atr"]

    def feats(e):
        d = 1 if e["dir"] == "long" else -1
        c = bars[e["b"]]["c"]
        prices = [r["price"] for r in e["reactions"]]
        outer = max(prices) if d == 1 else min(prices)
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        early = any((bars[q]["c"] - edge) * d > 0 for q in range(e["first_react"], e["b"]))
        return dict(pen_mid=(c - e["zone_price"]) * d / e["atr"], wick=bar_shape(bars[e["b"]], d, e["atr"])["wick_brk"],
                    outer=(c - outer) * d > 0, pen=pen(e), early=early)

    pool = [e for e in events if e["split"] == "explore" and e["time_utc"] < a.seen_from and e["b"] not in used]
    rnd = random.Random(a.seed if a.seed is not None else 20261106 + a.round)
    picked = []
    if a.design == "final":
        ev1 = json.loads(Path(a.events_v1).read_text())["events"]
        pools = dict(k0=pool, v1=[e for e in ev1 if e["split"] == "explore" and e["time_utc"] < a.seen_from
                                   and e["b"] not in used])
        taken = set()
        for name, src, cond, n in FINAL:
            cand = [e for e in pools[src] if e["b"] not in taken and cond(feats(e))]
            print(f"  層 {name}: 候補 {len(cand)}件 → {n}件")
            for e in rnd.sample(cand, n):
                taken.add(e["b"])
                picked.append((e, name))
    elif a.design == "bins":
        for lo, hi in BINS:
            cand = [e for e in pool if lo < pen(e) <= hi]
            picked += [(e, f"{lo}-{hi}") for e in rnd.sample(cand, a.per_bin)]
    else:
        taken = set()
        for name, cond, n in DESIGNS[a.design]:
            cand = [e for e in pool if e["b"] not in taken and cond(feats(e))]
            for e in rnd.sample(cand, n):
                taken.add(e["b"])
                picked.append((e, name))
    rnd.shuffle(picked)

    items, keys = [], []
    for i, (e, stratum) in enumerate(picked, 1):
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
        f = feats(e)
        keys.append(dict(id=qid, b=b, time_utc=e["time_utc"], dir=e["dir"], bin=stratum, pen_atr=round(pen(e), 4),
                         pen_mid=round(f["pen_mid"], 4), pred_v1=rule_v1(f), pred_v1b=rule_v1b(f), early_close=int(f["early"]),
                         beyond_outer=int((bars[b]["c"] - outer) * d > 0), outer_gap_atr=round((bars[b]["c"] - outer) * d / e["atr"], 4),
                         v6_break=int(pen(e) > 0.1),
                         v6_this_bar=int(pen(e) > 0.1 and not any(
                             (bars[q]["c"] - (e["zone_top"] if d == 1 else e["zone_bot"])) * d > 0.1 * atr_all[q - 1]
                             for q in range(e["first_react"], b))), wick_brk=round(shp["wick_brk"], 4), body_r=round(shp["body_r"], 4),
                         size=round(shp["size"], 4), n_react=e["n_react"], formation=e["formation"],
                         zone_top=e["zone_top"], zone_bot=e["zone_bot"], atr=round(e["atr"], 4)))

    (HERE / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(HERE / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"ブレイク判定 第{a.round}回: {len(items)}件（候補 {len(pool)}件、出題の仕方 {a.design}）")


if __name__ == "__main__":
    main()
