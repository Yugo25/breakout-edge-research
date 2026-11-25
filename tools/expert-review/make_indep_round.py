"""「独立した反応点」の規則の候補（第8.3版の候補）が、これまで「呼べる」とされた事象を消す食い違いを、本人に判定し直してもらうページ（2026-11-09）。

背景：久しぶりに戻って抜けた形の判定 第1回で、本人は「独立した複数点が反応している」かを基準にした（同じ形で以前「呼べる」とした6件のうち5件を
「迷う」「呼べない」に変えた）。この基準を規則にした候補（indep_x=1.0、far_f=3.0、far_rule=need3）は、判定済みの「呼べない」9件をすべて消すが、
第8.2版の判定 第1回で「呼べる」とした事象のうち9件も消す。この9件は新しい基準より前の判定なので、どちらが正しいかを本人に決めてもらう。
あわせて、候補が消す新しい事象（理由ごとに3件）と、候補が残す新しい事象2件を出題する。

消す理由 A：独立した反応点が1つだけ（続く反発の間に、線から 1.0×ATR 以上離れていない）。
消す理由 B：最後の反応点のあと線から 3.0×ATR 以上離れてからブレイクし、反応点が3つ未満（久しぶりに戻ってそのまま抜けた）。
使い方: python3 tools/expert-review/make_indep_round.py [--round 1] [--dir studies/06-aoi-v8-detection/results/indep_review]
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
sys.path.insert(0, str(HERE))
import tip_aoi as T  # noqa: E402
from breakout.data import load_bars, atr_series  # noqa: E402
from breakout.splits import split_of  # noqa: E402
from make_return_round import TEXT as RET_TEXT, SEEN_DIRS as RET_SEEN  # noqa: E402

P = T.PARAMS_V82
Q = dict(P, indep_x=1.0, far_f=3.0, far_rule="need3", approach_k=5, min_points=2)
SEEN_DIRS = RET_SEEN + ["studies/06-aoi-v8-detection/results/return_review"]
CONFLICT = ["v1-q04", "v1-q06", "v1-q09", "v1-q19", "v1-q10", "v1-q11", "v1-q12", "v1-q16", "v1-q25"]
PAD_BEFORE, MIN_BARS, GAP = 20, 80, 24
TEXT = [(o, n.replace("久しぶりに戻って抜けた形の判定", "独立した反応点の判定").replace("aoi_return_r", "aoi_indep_r"))
        for o, n in RET_TEXT]
TEXT = [(o, n) if "TAGS" not in o else
        (o, "const TAGS = ['反応しているのが1か所だけ', '反発が前の方だけ', '離れていた時間が長い', '離れた幅が大きい', "
            "'複数の独立した点が反応している', '線そのものに違和感', 'その他'];") for o, n in TEXT]


def reason(lg, e):
    """候補の規則で消える理由（A・B）か、残る（""）か。あわせて点の数と最後の点の後の離れ。"""
    s = 1 if e["dir"] == "long" else -1
    b, A, L = e["b"], e["atr"], s * e["L"]
    st = lg.line_state(b, L, A, lg.swings_upto(b - 1))
    pts, after = lg.points(st, b, A)
    if after >= Q["far_f"]:
        r = "" if len(pts) >= 3 else "B"
    else:
        r = "" if len(pts) >= Q["min_points"] else "A"
    return r, len(pts), after, st


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/indep_review"))
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    bars = load_bars()
    atr = atr_series(bars, 14)
    mir = T.mirror(bars)
    lgs = {1: T.Long(bars, atr, Q), -1: T.Long(mir, atr, Q)}
    ev, _ = T.detect(bars, P)                      # 第8.2版の事象から選ぶ
    seen = set()
    for d in SEEN_DIRS:
        for f in (ROOT / d).glob("round*_key.csv"):
            seen |= {int(r["b"]) for r in csv.DictReader(open(f))}
    v82 = {k["id"]: k for k in csv.DictReader(open(ROOT / "studies/06-aoi-v8-detection/results/v82_review/round1_key.csv"))}
    chosen = []
    for qid in CONFLICT:
        k = v82[qid]
        e = next(x for x in ev if x["dir"] == k["dir"] and x["b"] == int(k["b"]) and abs(x["L"] - float(k["line"])) < 1e-6)
        chosen.append((e, "V", qid))
    pools = {"A": [], "B": [], "": []}
    for e in ev:
        if split_of(bars, e["b"], 24) != "explore" or e["time_utc"] >= "2026-09-01" or any(abs(e["b"] - s) <= GAP for s in seen):
            continue
        pools[reason(lgs[1 if e["dir"] == "long" else -1], e)[0]].append(e)
    rnd = random.Random(20261109 + 900 * a.round)
    chosen += [(e, "A", "") for e in rnd.sample(pools["A"], 3)] + [(e, "B", "") for e in rnd.sample(pools["B"], 3)] \
        + [(e, "K", "") for e in rnd.sample(pools[""], 2)]
    rnd.shuffle(chosen)
    items, keys = [], []
    for i, (e, layer, src) in enumerate(chosen, 1):
        qid = f"i{a.round}-q{i:02d}"
        b, s = e["b"], (1 if e["dir"] == "long" else -1)
        r, npts, after, st = reason(lgs[s], e)
        marks = [q for g in st["rebounds"] for q in g]
        w0 = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[w0:b + 1]
        ext = (lambda q: bars[q]["h"]) if s == 1 else (lambda q: bars[q]["l"])
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - w0, p=ext(q)) for q in marks], touches=[], side=s))
        keys.append(dict(id=qid, layer=layer, src=src, b=b, time_utc=e["time_utc"], dir=e["dir"], line=round(e["L"], 3),
                         atr=round(e["atr"], 4), reason=r, points=npts, after_atr=round(after, 2), formation=e["formation"]))
    (out / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(out / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    page = (HERE / "template.html").read_text()
    for old, new in TEXT:
        assert old in page, old[:40]
        page = page.replace(old, new.replace("{r}", str(a.round)))
    page = page.replace("/*ITEMS*/null", (out / f"round{a.round}_items.json").read_text())
    (out / f"round{a.round}.html").write_text(page)
    print(f"第{a.round}回: {len(items)}件（食い違い {len(CONFLICT)}件、消える新しい事象 A3・B3、残る新しい事象 2。"
          f"候補 A {len(pools['A'])}・B {len(pools['B'])}・残る {len(pools[''])}）")


if __name__ == "__main__":
    main()
