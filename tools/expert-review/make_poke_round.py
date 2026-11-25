"""「実体が線を少し越えた足」で AOI が終わったと見るかを判定するページ（AOI 第8.2版の探索、2026-11-09）。

背景：本人は USDJPY（11-09）の線を「5本前に実体でブレイクしている」、XAUUSD 4180（10-16）を「反応の幅が大きすぎる」とした。
一方、第8.1版の判定 第1回で「呼べる」とした q02・q06・q09・q26 にも、線を 0.13〜0.29×ATR 越えて引けた足がある。
どこからを「実体でのブレイク」と見るかを決めるため、その4件と、第8.2版の候補の事象のうち同じ形のもの8件を出題する。

使い方: python3 tools/expert-review/make_poke_round.py [--round 1] [--dir studies/06-aoi-v8-detection/results/poke_review]
出力：round<N>_items.json・round<N>_key.csv・round<N>.html。チャートは線と、線を越えて引けた足（丸、終値の位置）を示す。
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
import tip_aoi as T  # noqa: E402
from breakout.data import load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

P = dict(T.PARAMS, min_react=1, min_tips=1, min_rebound=2, theta_rb=0.5, tip=0.15)
SEEN_DIRS = ["studies/01-rp001-aoi-breakbar-sem/results/stage0_review", "studies/03-rp003-break-confirmation/results/break_review", "studies/04-rp004-break-quality/results/stage0_review",
             "studies/04-rp004-break-quality/results/quality_review", "studies/06-aoi-v8-detection/results/compare_review", "studies/06-aoi-v8-detection/results/v81_review"]
FROM_V81 = ["v1-q02", "v1-q06", "v1-q09", "v1-q26"]
PAD_BEFORE, MIN_BARS, GAP = 20, 80, 24

TEXT = [
    ("<title>AOI判定 第1回</title>", "<title>実体で少し越えた足の判定 第{r}回</title>"),
    ("<h1>AOI判定 第1回</h1>", "<h1>実体で少し越えた足の判定 第{r}回</h1>"),
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。ブレイク足（青い背景）より後の値動きは見せていません。",
     "金色の線はAOI、丸は線を少し越えて引けた足（丸は終値の位置）です。丸の足の時点で、この線は実体でブレイクされた（AOIとして終わった）と見ますか。青い背景の足は、のちに線を大きく越えた足です。"),
    ('<span class="lg-zone">AOI（反応の高値・安値の範囲）</span>', ""),
    ('<span class="lg-price">AOIの価格（中央値）</span>', '<span class="lg-price">AOIの線</span>'),
    ('<span class="lg-react">反応（ヒゲがAOIを越えたものを含む）</span>', '<span class="lg-react">線を少し越えて引けた足（終値）</span>'),
    ('<span class="lg-touch">接触（AOIに届き、実体では越えなかった足。反応回数とは別に記録）</span>', ""),
    ('<span class="lg-break">ブレイク足</span>', '<span class="lg-break">のちに線を大きく越えた足</span>'),
    ("この帯は、AOIと呼べますか", "丸の足の時点で、この線は実体でブレイクされた（AOIとして終わった）と見ますか"),
    ('data-v="ok" aria-pressed="false">呼べる<', 'data-v="ok" aria-pressed="false">まだ終わっていない<'),
    ('data-v="ng" aria-pressed="false">呼べない<', 'data-v="ng" aria-pressed="false">もう終わった<'),
    ("理由（「呼べない」「迷う」のとき。複数選べます）", "理由（複数選べます）"),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（何を見て判断したか、など）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：越え方は浅いが、次の足ですぐ戻ったので、まだ生きている"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['越え方が浅い', '越え方が十分', '次の足ですぐ戻った', '越えた後もしばらく線の外にいた', '線そのものに違和感', 'その他'];"),
    ("（呼べる ${ok}件）", "（まだ終わっていない ${ok}件）"),
    ("aoi_review_r1", "aoi_poke_r{r}"),
]


def pokes(bs, e, L, A):
    """最初の反応から b−2 まで、終値が線 + tol_body×ATR を越えた足。"""
    return [q for q in range(e["first"], e["b"] - 1) if bs[q]["c"] > L + P["tol_body"] * A]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/poke_review"))
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    bars = load_bars()
    ev, atr = T.detect(bars, P)
    mir = T.mirror(bars)
    seen = set()
    for d in SEEN_DIRS:
        for f in (ROOT / d).glob("round*_key.csv"):
            seen |= {int(r["b"]) for r in csv.DictReader(open(f))}
    chosen = []
    v81 = {k["id"]: k for k in csv.DictReader(open(ROOT / "studies/06-aoi-v8-detection/results/v81_review/round1_key.csv"))}
    for qid in FROM_V81:
        k = v81[qid]
        b, A = int(k["b"]), float(k["atr"])
        e = next(x for x in ev if x["dir"] == k["dir"] and abs(x["b"] - b) <= 2 and abs(x["L"] - float(k["line"])) <= 0.25 * A)
        chosen.append((e, "V", qid))
    pool = []
    for e in ev:
        if split_of(bars, e["b"], 24) != "explore" or e["time_utc"] >= "2026-09-01" or any(abs(e["b"] - s) <= GAP for s in seen):
            continue
        s = 1 if e["dir"] == "long" else -1
        bs = bars if s == 1 else mir
        if pokes(bs, e, s * e["L"], e["atr"]):
            pool.append(e)
    rnd = random.Random(20261109 + 300 * a.round)
    chosen += [(e, "N", "") for e in rnd.sample(pool, a.n)]
    rnd.shuffle(chosen)
    items, keys = [], []
    for i, (e, layer, src) in enumerate(chosen, 1):
        qid = f"p{a.round}-q{i:02d}"
        b, s = e["b"], (1 if e["dir"] == "long" else -1)
        bs = bars if s == 1 else mir
        pk = pokes(bs, e, s * e["L"], e["atr"])
        st = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[st:b + 1]
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - st, p=bars[q]["c"]) for q in pk], touches=[], side=s))
        keys.append(dict(id=qid, layer=layer, src=src, b=b, time_utc=e["time_utc"], dir=e["dir"], line=round(e["L"], 3),
                         atr=round(e["atr"], 4), poke_bars=" ".join(str(q) for q in pk),
                         poke_close_atr=" ".join(f"{(bs[q]['c'] - s * e['L']) / e['atr']:.2f}" for q in pk),
                         poke_bars_before_b=" ".join(str(b - q) for q in pk)))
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
    print(f"第{a.round}回: {len(items)}件（第8.1版の判定から {len(FROM_V81)}件、新しい事象 {a.n}件。候補 {len(pool)}件）")


if __name__ == "__main__":
    main()
