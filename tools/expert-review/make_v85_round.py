"""AOI の強さを本人が伏せて評価するページ（第8.5版の準備、2026-11-10）。

背景：5分足の検証（studies/06-aoi-v8-detection/reports/2026-11-10-aoi-v84-exec-5m.md §5）で、線に届いた直後の成果は「はみ出した足のない線」
「最後の反応のあと深く離れて戻ってきた線」で高かった。本人の方針は「1h足の確定ブレイクを待つ」（決定 No.21）。
規則を直す前に、第8.4版の確定ブレイクを 2×2（はみ出し なし／あり × 離れた深さ 深い／浅い）から同じ数ずつ選び、
どの区分かを伏せて、本人に AOI の強さを評価してもらう。ブレイク足より後の値動きは見せない。

  はみ出し：形成中に、実体が線を 0.1×ATR、またはヒゲが 0.6×ATR より深く越えた足の数（第8.4版の pokes）
  離れた深さ：最後の反応の足からブレイク足の前までに、線からいちばん離れた幅 ÷ ATR（dep_last）。銘柄ごとの中央値で分ける

使い方: python3 tools/expert-review/make_v85_round.py [--round 1] [--per-cell 4]   （先に diagnose_v84.py を2銘柄で実行）
出力:   studies/06-aoi-v8-detection/results/v85_review/round<N>.html、round<N>_items.json、round<N>_key.csv（評価が終わるまで見ない）
"""
import argparse
import csv
import json
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

SEEN_DIRS = ["studies/01-rp001-aoi-breakbar-sem/results/stage0_review", "studies/03-rp003-break-confirmation/results/break_review", "studies/04-rp004-break-quality/results/stage0_review",
             "studies/04-rp004-break-quality/results/quality_review", "studies/06-aoi-v8-detection/results/compare_review", "studies/06-aoi-v8-detection/results/v81_review",
             "studies/06-aoi-v8-detection/results/poke_review", "studies/06-aoi-v8-detection/results/v82_review", "studies/06-aoi-v8-detection/results/return_review",
             "studies/06-aoi-v8-detection/results/indep_review", "studies/06-aoi-v8-detection/results/v85_review"]
PAD_BEFORE, MIN_BARS, GAP = 20, 80, 24

TEXT = [
    ("<title>AOI判定 第1回</title>", "<title>AOI の強さの評価 第{r}回</title>"),
    ("<h1>AOI判定 第1回</h1>", "<h1>AOI の強さの評価 第{r}回</h1>"),
    ("機械が検出したAOI（金色の帯）を見て、あなたがAOIと呼べるかを判定してください。ブレイク足（青い背景）より後の値動きは見せていません。XAUUSD 1h足・時刻はUTC。",
     "金色の線は AOI、丸は反応として数えた足、青い背景の足は終値で確定したブレイク足です。この AOI のブレイクを、あなたの基準で「強い・中くらい・弱い」に分けてください。ブレイク足より後の値動きは見せていません。XAUUSD と EURUSD の 1h足・時刻はUTC。"),
    ('<span class="lg-zone">AOI（反応の高値・安値の範囲）</span>', ""),
    ('<span class="lg-price">AOIの価格（中央値）</span>', '<span class="lg-price">AOIの線</span>'),
    ('<span class="lg-react">反応（ヒゲがAOIを越えたものを含む）</span>', '<span class="lg-react">反応として数えた足</span>'),
    ('<span class="lg-touch">接触（AOIに届き、実体では越えなかった足。反応回数とは別に記録）</span>', ""),
    ("この帯は、AOIと呼べますか", "この AOI のブレイクは、どのくらい強いですか"),
    ('data-v="ok" aria-pressed="false">呼べる<', 'data-v="ok" aria-pressed="false">強い<'),
    ('data-v="ng" aria-pressed="false">呼べない<', 'data-v="ng" aria-pressed="false">弱い<'),
    ('data-v="maybe" aria-pressed="false">迷う<', 'data-v="maybe" aria-pressed="false">中くらい<'),
    ("メモ（自分ならどの価格をAOIにするか、など）", "メモ（何を見て強い・弱いと判断したか）"),
    ("例：本当のAOIは帯より少し上の、2回止められた高値", "例：線がきれいにそろっていて、しっかり離れてから戻ってきている"),
    ("const TAGS = ['反応が弱い・少ない', '反応の価格がそろっていない', '帯が広すぎる・狭すぎる', '別の価格を見ている', 'もっと長い期間のAOIを見る', '上位足の文脈が足りない', 'その他'];",
     "const TAGS = ['線がきれいにそろっている', '線をはみ出した足がある', '反発でしっかり離れている', '反発が浅い・線に張りついている', '勢いよく抜けた', 'ブレイク足が伸びすぎ・弱い', '形成が短い・長い', '上位足の文脈', 'AOI と呼べない', 'その他'];"),
    ("（呼べる ${ok}件）", "（強い ${ok}件）"),
    ("aoi_review_r1", "aoi_v85_r{r}"),
    ("v.toFixed(step < 1 ? 2 : 1)", "v.toFixed(step < 0.01 ? 4 : step < 1 ? 2 : 1)"),        # EURUSD の目盛り
    ("it.price.toFixed(2)", "it.price.toFixed(it.price < 20 ? 5 : 2)"),
]


def features(bars, e):
    s = 1 if e["dir"] == "long" else -1
    last = e["touches"][-1]
    lo = min((s * bars[q]["l"] if s == 1 else -bars[q]["h"]) for q in range(last, e["b"]))
    return dict(pokes=len(e["pokes"]), dep_last=max(0.0, (s * e["L"] - lo) / e["atr"]), gap_last=e["b"] - last)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--per-cell", type=int, default=4, help="銘柄 × 区分ごとの件数（買い・売り半分ずつ）")
    ap.add_argument("--dir", default=str(ROOT / "studies/06-aoi-v8-detection/results/v85_review"))
    a = ap.parse_args()
    out = Path(a.dir)
    out.mkdir(parents=True, exist_ok=True)
    seen = set()
    for d in SEEN_DIRS:
        for f in (ROOT / d).glob("round*_key.csv"):
            if f == out / f"round{a.round}_key.csv":        # 作り直しても同じ出題になるよう、この回自身は除く
                continue
            for r in csv.DictReader(open(f)):
                if r.get("b") and r.get("sym", "XAUUSD") == "XAUUSD":
                    seen.add(("XAUUSD", int(r["b"])))
                elif r.get("b"):
                    seen.add((r["sym"], int(r["b"])))
    rnd = random.Random(20261110 + 700 * a.round)
    chosen = []
    counts = {}
    for sym in ("XAUUSD", "EURUSD"):
        bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
        ev = json.loads((ROOT / f"work/aoi_v8/v84_events_{sym.lower()}.json").read_text())
        ev = [e for e in ev if split_of(bars, e["b"], 24) == "explore" and e["time_utc"] < "2026-09-01"]
        for e in ev:
            e.update(features(bars, e))
        med = statistics.median(e["dep_last"] for e in ev)
        pool = [e for e in ev if not any(s == sym and abs(e["b"] - b) <= GAP for s, b in seen)]
        for clean in (1, 0):
            for deep in (1, 0):
                for side in ("long", "short"):
                    c = [e for e in pool if (e["pokes"] == 0) == bool(clean) and (e["dep_last"] > med) == bool(deep) and e["dir"] == side]
                    counts[(sym, clean, deep, side)] = len(c)
                    for e in rnd.sample(c, a.per_cell // 2):
                        chosen.append((sym, bars, e, clean, deep, med))
    rnd.shuffle(chosen)
    items, keys = [], []
    for i, (sym, bars, e, clean, deep, med) in enumerate(chosen, 1):
        qid = f"s{a.round}-q{i:02d}"
        b, s = e["b"], (1 if e["dir"] == "long" else -1)
        w0 = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[w0:b + 1]
        ext = (lambda q: bars[q]["h"]) if s == 1 else (lambda q: bars[q]["l"])
        items.append(dict(id=qid, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - w0, p=ext(q)) for q in e["touches"]], touches=[], side=s))
        keys.append(dict(id=qid, sym=sym, b=b, time_utc=e["time_utc"], dir=e["dir"], line=round(e["L"], 5), atr=round(e["atr"], 5),
                         clean=clean, deep=deep, pokes=e["pokes"], dep_last=round(e["dep_last"], 3), dep_median=round(med, 3),
                         gap_last=e["gap_last"], points=e["points"], rebounds=len(e["tips"]), formation=e["formation"]))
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
    print(f"第{a.round}回: {len(items)}件（銘柄2 × はみ出し2 × 深さ2 × 向き2、各 {a.per_cell // 2}件）。候補の最小 {min(counts.values())}件")


if __name__ == "__main__":
    main()
