"""第7版と第8版の候補（線ベース）を並べて比べる判定ページの出題を作る（AOI 第8版の探索、2026-11-09）。

使い方: python3 tools/expert-review/make_compare_round.py [--round 1] [--dir studies/06-aoi-v8-detection/results/compare_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ（線 A・B のどちらが第7版かは書かない）
    round<N>_key.csv     出題と事象の対応、線 A・B の版、第8版で事象にならない理由（判定が終わるまで見ない）

対象は、段階0で本人が判定した事象（studies/06-aoi-v8-detection/pipeline/check_stage0.py）のうち、第8版の候補
（w_poke=1・tol=0.1・away=0.5・min_touch=3・block なし、帯の近さ 0.6×ATR）で
  層 K：「呼べる」なのに、第8版では事象にならない（なし）か、帯から離れた別の線を選ぶ（別の線）
  層 N：「呼べない」なのに、第8版でも同じ帯の近くで事象になる
もの。別の線は第8版が選んだ線を、なしは判定した帯の近く（±0.6×ATR）で点数の最も高い線を、事象にならない理由と一緒に示す。
線 A・B のどちらを第7版にするかは、乱数（シード固定）で決める。
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
import check_stage0 as S  # noqa: E402
import line_aoi as V  # noqa: E402
from breakout.data import load_bars, atr_series  # noqa: E402

P = dict(V.PARAMS, w_poke=1.0)
MATCH = 0.6
PAD_BEFORE = 15
MIN_BARS = 70


def near_line(bars, atr, it):
    """判定した帯の近くで、点数の最も高い線（事象にならない理由つき）。"""
    b, s = it["b"], (1 if it["dir"] == "long" else -1)
    bs = bars if s == 1 else V.mirror(bars)
    A = atr[b - 1]
    z = sorted([s * it["top"], s * it["bot"]])
    p = dict(P, min_touch=1)
    best = None
    for L in sorted({V.body_hi(bs[q]) for q in range(b - P["form_max"], b)}):
        if not (z[0] - MATCH * A <= L <= z[1] + MATCH * A):
            continue
        st = V.line_state(bs, A, b, L, p)
        if st and (best is None or (st["score"], L) > (best["score"], best["L"])):
            best = st
    if best is None:
        return None, "線の候補なし"
    why = []
    if len(best["touches"]) < P["min_touch"]:
        why.append(f"反応{len(best['touches'])}本")
    f = b - best["first"]
    if not (P["form_min"] <= f <= P["form_max"]):
        why.append(f"形成{f}本")
    if not bs[b]["c"] > best["L"] + P["brk"] * A:
        why.append("終値がブレイクの線に届かない")
    return dict(best, L=s * best["L"]), "・".join(why) or "（事象になる）"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/compare_review"))
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    bars = load_bars()
    atr = atr_series(bars, 14)
    picked = []
    for it in S.items():
        cat, e = S.classify(bars, it, P, near=MATCH)
        if it["verdict"] == "ok" and cat in ("なし", "別の線"):
            layer = "K"
        elif it["verdict"] == "ng" and cat.startswith("同じ帯"):
            layer = "N"
        else:
            continue
        if e is not None:            # 同じ帯：その事象の線。別の線：第8版が選んだ線
            line = dict(L=e["L"], touches=e["touches"], first=e["first"])
            why = "（事象になる）" if cat.startswith("同じ帯") else "第8版は別の線を選ぶ"
            b8 = e["b"]
        else:
            line, why = near_line(bars, atr, it)
            b8 = None
        picked.append((it, layer, cat, line, why, b8))
    rnd = random.Random(20261109 + a.round)
    rnd.shuffle(picked)
    items, keys = [], []
    for i, (it, layer, cat, line, why, b8) in enumerate(picked, 1):
        qid = f"c{a.round}-q{i:02d}"
        b = it["b"]
        first = min([b - 10] + ([line["first"]] if line else []))
        # 第7版の反応の足（判定のときに見せた items から読む）
        src = json.loads((ROOT / {"第1版": "studies/01-rp001-aoi-breakbar-sem/results/stage0_review/round1_items.json",
                                  "第3版": "studies/01-rp001-aoi-breakbar-sem/results/stage0_review/round3_items.json",
                                  "第6版": "studies/01-rp001-aoi-breakbar-sem/results/stage0_review/round5_items.json",
                                  "第7版": "studies/04-rp004-break-quality/results/stage0_review/round1_items.json"}[it["ver"]]).read_text())
        old = next(x for x in src if x["id"] == it["id"])
        t0 = old["t"][0]
        s0 = next(q for q in range(b, -1, -1) if bars[q]["t"] == t0)
        v7_reacts = [s0 + r["i"] for r in old["reacts"]]
        first = min([first] + v7_reacts)
        s = max(0, min(first - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[s:b + 1]
        A = atr[b - 1]
        v7 = dict(band=[it["bot"], it["top"]], marks=[q - s for q in v7_reacts if q >= s])
        v8 = None
        if line:
            L = line["L"]
            v8 = dict(band=[L - P["tol"] * A, L + P["tol"] * A], line=L, marks=[q - s for q in line["touches"] if q >= s])
        a_is_v7 = rnd.random() < 0.5
        A_, B_ = (v7, v8) if a_is_v7 else (v8, v7)
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], side=1 if it["dir"] == "long" else -1,
                          A=A_, B=B_))
        keys.append(dict(id=qid, layer=layer, src_id=it["id"], src_ver=it["ver"], src_verdict=it["verdict"],
                         src_note=it["note"], b=b, time_utc=it["time"], dir=it["dir"],
                         A="第7版" if a_is_v7 else "第8版", B="第8版" if a_is_v7 else "第7版",
                         v7_bot=it["bot"], v7_top=it["top"], v8_line=None if not line else round(line["L"], 3),
                         v8_touches=None if not line else len(line["touches"]), v8_cat=cat, v8_event_b=b8, v8_why=why,
                         atr=round(A, 4)))
    (out / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(out / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    print(f"第{a.round}回: {len(items)}件（層 K {sum(k['layer'] == 'K' for k in keys)}・層 N {sum(k['layer'] == 'N' for k in keys)}）")
    for k in keys:
        print(f"  {k['id']} {k['layer']} {k['src_ver']} {k['src_id']} {k['time_utc']} {k['dir']} A={k['A']} 第8版 {k['v8_line']} 反応{k['v8_touches']} {k['v8_cat']} {k['v8_why']}")


if __name__ == "__main__":
    main()
