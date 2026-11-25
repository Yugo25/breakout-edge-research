"""「早めに反発 → 大きく長く離れる → 久しぶりに戻ってそのまま抜ける」形を、AOI のブレイクと見るかの判定ページ（AOI 第8.2版の探索、2026-11-09）。

背景：本人は XAUUSD 9月の 4340・4338・4360・4380 を「最初の方に少し反応して、ずっと大きく離れ、久しぶりに到達してそのまま抜けるのは、
AOI のブレイクとは言えない。前の高値で一回反応した価格を抜けただけ」とした（F8）。一方、第8.2版の判定 第1回で「呼べる」とした事象にも、
同じ形（最後に線から 2.5×ATR 以上離れてから、反発0〜1回でブレイク）が多い。どちらに寄せるかを決めるため、
その「呼べる」6件と、同じ形の新しい事象6件、同じ形でない新しい事象2件（対照）を出題する。

形 R：線から最後に 2.5×ATR 以上離れた後（その間の安値で測る）、ブレイクまでに数えた反発が1回以下。
使い方: python3 tools/expert-review/make_return_round.py [--round 1] [--dir studies/06-aoi-v8-detection/results/return_review]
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
from breakout.data import load_bars, atr_series  # noqa: E402
from breakout.splits import split_of  # noqa: E402

P = T.PARAMS_V82
FAR = 2.5
SEEN_DIRS = ["studies/01-rp001-aoi-breakbar-sem/results/stage0_review", "studies/03-rp003-break-confirmation/results/break_review", "studies/04-rp004-break-quality/results/stage0_review",
             "studies/04-rp004-break-quality/results/quality_review", "studies/06-aoi-v8-detection/results/compare_review", "studies/06-aoi-v8-detection/results/v81_review",
             "studies/06-aoi-v8-detection/results/poke_review", "studies/06-aoi-v8-detection/results/v82_review"]
FROM_V82 = ["v1-q02", "v1-q03", "v1-q13", "v1-q20", "v1-q24", "v1-q30"]
PAD_BEFORE, MIN_BARS, GAP = 20, 80, 24

TEXT = [
    ("<title>AOI判定 第1回</title>", "<title>久しぶりに戻って抜けた形の判定 第{r}回</title>"),
    ("<h1>AOI判定 第1回</h1>", "<h1>久しぶりに戻って抜けた形の判定 第{r}回</h1>"),
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。ブレイク足（青い背景）より後の値動きは見せていません。",
     "金色の線はAOI、丸は反発として数えた足、青い背景の足はブレイク足です。この足は「AOIのブレイク」と言えますか。それとも「前の高値（安値）を抜けただけ」ですか。ブレイク足より後の値動きは見せていません。"),
    ('<span class="lg-zone">AOI（反応の高値・安値の範囲）</span>', ""),
    ('<span class="lg-price">AOIの価格（中央値）</span>', '<span class="lg-price">AOIの線</span>'),
    ('<span class="lg-react">反応（ヒゲがAOIを越えたものを含む）</span>', '<span class="lg-react">反発として数えた足</span>'),
    ('<span class="lg-touch">接触（AOIに届き、実体では越えなかった足。反応回数とは別に記録）</span>', ""),
    ("この帯は、AOIと呼べますか", "この足は、AOIのブレイクと言えますか"),
    ('data-v="ok" aria-pressed="false">呼べる<', 'data-v="ok" aria-pressed="false">AOIのブレイク<'),
    ('data-v="ng" aria-pressed="false">呼べない<', 'data-v="ng" aria-pressed="false">前の高安値を抜けただけ<'),
    ("理由（「呼べない」「迷う」のとき。複数選べます）", "理由（複数選べます）"),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（何を見て判断したか、など）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：反発は前の方だけで、戻ってきたときには何も反応せずに抜けた"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['反発が前の方だけ', '戻ってきてから反応している', '離れていた時間が長い', '離れた幅が大きい', '最初の反発が小さい', '線そのものに違和感', 'その他'];"),
    ("（呼べる ${ok}件）", "（AOIのブレイク ${ok}件）"),
    ("aoi_review_r1", "aoi_return_r{r}"),
]


def shape_r(bs, atr, e, lg):
    """形 R か。返り値：(当てはまるか, 最後に FAR×ATR 以上離れた後の反発の回数, 最後の離れの大きさ)。"""
    s = 1 if e["dir"] == "long" else -1
    b, A, L = e["b"], e["atr"], s * e["L"]
    st = lg.line_state(b, L, A, lg.swings_upto(b - 1))
    eps = st["rebounds"]
    segs = [(eps[i][-1], eps[i + 1][0]) for i in range(len(eps) - 1)] + [(eps[-1][-1], b)]
    exc = [max([L - bs[q]["l"] for q in range(a + 1, c)] + [0]) / A for a, c in segs]
    far = [i for i, x in enumerate(exc) if x >= FAR]
    if not far:
        return False, len(eps), max(exc)
    after = len(eps) - 1 - far[-1]
    return after <= 1, after, exc[far[-1]]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/return_review"))
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    bars = load_bars()
    atr = atr_series(bars, 14)
    mir = T.mirror(bars)
    lgs = {1: T.Long(bars, atr, P), -1: T.Long(mir, atr, P)}
    ev, _ = T.detect(bars, P)
    seen = set()
    for d in SEEN_DIRS:
        for f in (ROOT / d).glob("round*_key.csv"):
            seen |= {int(r["b"]) for r in csv.DictReader(open(f))}
    chosen = []
    v82 = {k["id"]: k for k in csv.DictReader(open(ROOT / "studies/06-aoi-v8-detection/results/v82_review/round1_key.csv"))}
    for qid in FROM_V82:
        k = v82[qid]
        e = next(x for x in ev if x["dir"] == k["dir"] and x["b"] == int(k["b"]) and abs(x["L"] - float(k["line"])) < 1e-6)
        chosen.append((e, "V", qid))
    pool_r, pool_c = [], []
    for e in ev:
        if split_of(bars, e["b"], 24) != "explore" or e["time_utc"] >= "2026-09-01" or any(abs(e["b"] - s) <= GAP for s in seen):
            continue
        s = 1 if e["dir"] == "long" else -1
        ok, after, ex = shape_r(bars if s == 1 else mir, atr, e, lgs[s])
        (pool_r if ok else pool_c).append(e)
    rnd = random.Random(20261109 + 700 * a.round)
    chosen += [(e, "R", "") for e in rnd.sample(pool_r, 6)] + [(e, "C", "") for e in rnd.sample(pool_c, 2)]
    rnd.shuffle(chosen)
    items, keys = [], []
    for i, (e, layer, src) in enumerate(chosen, 1):
        qid = f"r{a.round}-q{i:02d}"
        b, s = e["b"], (1 if e["dir"] == "long" else -1)
        bs = bars if s == 1 else mir
        ok, after, ex = shape_r(bs, atr, e, lgs[s])
        st = lgs[s].line_state(b, s * e["L"], e["atr"], lgs[s].swings_upto(b - 1))
        marks = [q for g in st["rebounds"] for q in g]
        w0 = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[w0:b + 1]
        ext = (lambda q: bars[q]["h"]) if s == 1 else (lambda q: bars[q]["l"])
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - w0, p=ext(q)) for q in marks], touches=[], side=s))
        keys.append(dict(id=qid, layer=layer, src=src, b=b, time_utc=e["time_utc"], dir=e["dir"], line=round(e["L"], 3),
                         atr=round(e["atr"], 4), shape_r=int(ok), rebounds=len(st["rebounds"]), rebounds_after_far=after,
                         far_atr=round(ex, 2), formation=e["formation"]))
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
    print(f"第{a.round}回: {len(items)}件（第8.2版の判定から {len(FROM_V82)}件、形 R の新しい事象 6件、対照 2件。候補 R {len(pool_r)}件・対照 {len(pool_c)}件）")


if __name__ == "__main__":
    main()
