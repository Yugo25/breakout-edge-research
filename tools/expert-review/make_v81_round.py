"""第8.1版・第8.2版の候補（studies/06-aoi-v8-detection/pipeline/tip_aoi.py の PARAMS・PARAMS_V82、--version）が検出した AOI を、本人が「AOI と呼べるか」判定するページを作る（探索、2026-11-09）。

使い方: python3 tools/expert-review/make_v81_round.py [--version v81|v82] [--round 1] [--n 30] [--dir studies/06-aoi-v8-detection/results/v81_review]
出力（--dir に作る）:
    round<N>_items.json  ページに埋め込むチャートのデータ
    round<N>_key.csv     出題と事象の対応（判定が終わるまで見ない）
    round<N>.html        判定ページ（tools/expert-review/template.html を、線の表示と第8.1版用の文言に差し替えたもの）

候補は XAUUSD（Dukascopy）の探索期間の事象で、--seen-from 以降と、これまでの判定（段階0・ブレイク・続伸する形・線の比較）で
出題した足の前後 24 本以内は除く（同じ AOI を見せないため）。買い・売りを半数ずつ、乱数（シード固定）で選ぶ。
これは探索のための判定で、版を固定するための最終確認ではない。
"""
import argparse
import csv
import datetime as dt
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

SEEN_DIRS = ["studies/01-rp001-aoi-breakbar-sem/results/stage0_review", "studies/03-rp003-break-confirmation/results/break_review", "studies/04-rp004-break-quality/results/stage0_review",
             "studies/04-rp004-break-quality/results/quality_review", "studies/06-aoi-v8-detection/results/compare_review"]
SEEN_DIRS_V82 = SEEN_DIRS + ["studies/06-aoi-v8-detection/results/v81_review", "studies/06-aoi-v8-detection/results/poke_review"]   # 第8.2版では、第8.1版の判定・浅い抜けの判定で見た足も除く
GAP = 24
PAD_BEFORE = 20
MIN_BARS = 80

TEXT = [
    ("<title>AOI判定 第1回</title>", "<title>AOI判定（第8.1版の候補 第{r}回）</title>"),
    ("<h1>AOI判定 第1回</h1>", "<h1>AOI判定（第8.1版の候補 第{r}回）</h1>"),
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。",
     "新しい方法（第8.1版の候補）が検出したAOI（金色の線）を見て、あなたがAOIと呼べるか、この足でのブレイクとしてよいかを判定してください。"),
    ('<span class="lg-zone">AOI（反応の高値・安値の範囲）</span>', ""),
    ('<span class="lg-price">AOIの価格（中央値）</span>', '<span class="lg-price">AOIの線</span>'),
    ('<span class="lg-react">反応（ヒゲがAOIを越えたものを含む）</span>', '<span class="lg-react">反応として数えた足</span>'),
    ('<span class="lg-touch">接触（AOIに届き、実体では越えなかった足。反応回数とは別に記録）</span>', ""),
    ("この帯は、AOIと呼べますか", "この線は、AOIと呼べますか（この足でのブレイクとして）"),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（自分ならどの価格をAOIにするか、どの足を反応と数えるか、など）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：線は 1508 の方がよい。左端の2本は別のAOIの反応"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['反応が弱い・少ない', 'ヒゲ先がそろっていない', '別の価格を見ている', '別の線の高値（安値）に内包されている', '反応の数え方が違う', 'ブレイク足より前に既にブレイクされている', 'まだブレイクしていない', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];"),
    ("aoi_review_r1", "aoi_review_v81_r{r}"),
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/v81_review"))
    ap.add_argument("--seen-from", default="2026-09-01")
    ap.add_argument("--version", choices=["v81", "v82"], default="v81")
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    bars = load_bars()
    seen = set()
    for d in (SEEN_DIRS if a.version == "v81" else SEEN_DIRS_V82):
        for f in (ROOT / d).glob("round*_key.csv"):
            seen |= {int(r["b"]) for r in csv.DictReader(open(f))}
    for f in out.glob("round*_key.csv"):
        if f.name != f"round{a.round}_key.csv":
            seen |= {int(r["b"]) for r in csv.DictReader(open(f))}
    P = T.PARAMS if a.version == "v81" else T.PARAMS_V82
    ev, atr = T.detect(bars, P)
    pool = [e for e in ev if split_of(bars, e["b"], 24) == "explore" and e["time_utc"] < a.seen_from
            and all(abs(e["b"] - s) > GAP for s in seen)]
    rnd = random.Random(20261109 + 100 * a.round + (0 if a.version == "v81" else 5000))
    picked = []
    for d in ("long", "short"):
        cand = [e for e in pool if e["dir"] == d]
        picked += rnd.sample(cand, a.n // 2)
        print(f"  {d}: 候補 {len(cand)}件 → {a.n // 2}件")
    rnd.shuffle(picked)
    items, keys = [], []
    for i, e in enumerate(picked, 1):
        qid = f"v{a.round}-q{i:02d}"
        b, d = e["b"], (1 if e["dir"] == "long" else -1)
        s = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[s:b + 1]
        ext = (lambda q: bars[q]["h"]) if d == 1 else (lambda q: bars[q]["l"])
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - s, p=ext(q)) for q in e["touches"]], touches=[], side=d))
        keys.append(dict(id=qid, b=b, time_utc=e["time_utc"], dir=e["dir"], line=round(e["L"], 3),
                         n_react=len(e["touches"]), n_tips=len(e["tips"]), n_bodies=len(e["bodies"]),
                         n_pokes=len(e["pokes"]), formation=e["formation"], atr=round(e["atr"], 4),
                         version=a.version))
    (out / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(out / f"round{a.round}_key.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    page = (HERE / "template.html").read_text()
    for old, new in TEXT:
        assert old in page, old[:40]
        new = new.replace("{r}", str(a.round))
        if a.version == "v82":
            new = new.replace("第8.1版", "第8.2版").replace("aoi_review_v81_", "aoi_review_v82_")
        page = page.replace(old, new)
    page = page.replace("/*ITEMS*/null", (out / f"round{a.round}_items.json").read_text())
    (out / f"round{a.round}.html").write_text(page)
    print(f"第{a.round}回: {len(items)}件（候補 {len(pool)}件、全事象 {len(ev)}件）")


if __name__ == "__main__":
    main()
