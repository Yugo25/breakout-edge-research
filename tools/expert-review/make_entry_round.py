"""1h の確定ブレイクのあと、5分足のスイング抜けで入る場面を、本人が1件ずつ検討するページ（2026-11-11）。

背景：本人の方針（決定 No.21・25）は「1h 足で AOI の確定ブレイクを確認し、5分足に落としてエントリーのタイミングをはかる」。
5分足のスイングハイ（売りはスイングロー）を終値で抜けた足で入る形（studies/06-aoi-v8-detection/pipeline/entry_5m_swing.py、k=3、RR 1:1.5）を土台に、
数より1件ずつの考察で要素を言葉にする。物語の後付けを防ぐため、次のようにする。
  ・入った後の値動きは見せない。本人は「この足で入る／別の所で入る／見送る」と理由を先に書き、結果はそのあとで見る
  ・勝ち（TP）と負け（SL）を、見た目の条件が近いものどうしで対にして出す（どれが対かは伏せ、順番も混ぜる）
    対の条件：同じ銘柄・同じ向き、R÷ATR の比が 0.8〜1.25、待ち時間の区分（30分以下／30〜90分／90分超）が同じ、
    起点（SL）が AOI の線より下か上かが同じ
  ・層：銘柄2 × 起点の位置2（前回、起点が線より下の取引だけがコストなしでプラスだった）、各層 PAIRS 組

使い方: python3 tools/expert-review/make_entry_round.py [--round 1] [--pairs 2]   （先に entry_5m_swing.py を実行）
出力:   studies/06-aoi-v8-detection/results/entry_review/round<N>.html、round<N>_items.json、round<N>_key.csv（評価が終わるまで見ない）
"""
import argparse
import csv
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.argv_saved = sys.argv
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
from breakout.data import load_bars  # noqa: E402

K = 3
PAD_BEFORE, MIN_BARS = 20, 80
TAGS = ["AOI が良い", "AOI が弱い", "ブレイク足が良い", "ブレイク足が伸びすぎ・ヒゲが長い", "AOI まで押してから上げた", "押しが浅い・押していない",
        "スイングが小さすぎる", "SL が近すぎる", "SL が遠すぎる", "勢いがある", "勢いが弱い・もみ合い", "先に水準が控えている",
        "上位足の流れ", "時間帯", "待ちすぎた・遅い", "その他"]
UNIT = {"XAUUSD": (1.0, "ドル", 2), "EURUSD": (1e4, "pips", 1)}


def m5_arrays(sym):
    import gzip
    b = json.loads(gzip.open(ROOT / f"data/ohlcv-5m-dukascopy/{sym}.json.gz").read())["bars"]
    return np.array(b["t"]), {k: np.array(b[k], float) for k in "ohlc"}


def wait_bin(w):
    return 0 if w <= 30 else 1 if w <= 90 else 2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, default=1)
    ap.add_argument("--pairs", type=int, default=2, help="層（銘柄 × 起点の位置）ごとの対の数")
    a = ap.parse_args(sys.argv_saved[1:])
    out = ROOT / "studies/06-aoi-v8-detection/results/entry_review"
    out.mkdir(parents=True, exist_ok=True)
    rnd = random.Random(20261111 + 100 * a.round)
    T = pd.read_csv(ROOT / "studies/06-aoi-v8-detection/results/entry_5m_swing/trades.csv.gz")
    T = T[(T.k == K) & (T.spread > 0) & (T.skip.isna() | (T.skip == "")) & T.res.isin(["TP", "SL"])].copy()
    seen = set()
    f = out / f"round{a.round}_key.csv"
    for g in out.glob("round*_key.csv"):
        if g != f:
            seen |= {(r["sym"], int(r["b"])) for r in csv.DictReader(open(g))}
    chosen = []
    for sym in ("XAUUSD", "EURUSD"):
        ev = {(e["b"], e["dir"]): e for e in json.loads((ROOT / f"work/aoi_v8/v84_events_{sym.lower()}.json").read_text())}
        X = T[T.sym == sym].copy()
        X["L"] = [ev[(b, "long" if d == 1 else "short")]["L"] * d for b, d in zip(X.b, X.d)]
        X["atr"] = [ev[(b, "long" if d == 1 else "short")]["atr"] for b, d in zip(X.b, X.d)]
        X["below"] = X.sl < X.L
        X["wb"] = X.wait.map(wait_bin)
        X = X[[(sym, b) not in seen for b in X.b]]
        for below in (True, False):
            W = X[(X.below == below) & (X.res == "TP")].sample(frac=1, random_state=rnd.randint(0, 10 ** 6))
            Lz = X[(X.below == below) & (X.res == "SL")]
            used = set()
            n = 0
            for w in W.itertuples():
                c = Lz[(Lz.d == w.d) & (Lz.wb == w.wb) & (Lz.r_atr / w.r_atr).between(0.8, 1.25) & ~Lz.b.isin(used | {w.b})]
                if len(c) == 0 or w.b in used:
                    continue
                l_ = c.iloc[rnd.randrange(len(c))]
                used |= {w.b, l_.b}
                pid = f"{sym[:3]}{'下' if below else '上'}{n + 1}"
                chosen += [(sym, w._asdict(), pid), (sym, l_.to_dict(), pid)]
                n += 1
                if n == a.pairs:
                    break
    rnd.shuffle(chosen)
    data = {s: (load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{s}.json"), m5_arrays(s),
                {(e["b"], e["dir"]): e for e in json.loads((ROOT / f"work/aoi_v8/v84_events_{s.lower()}.json").read_text())}) for s in UNIT}
    items, keys = [], []
    for i, (sym, r, pid) in enumerate(chosen, 1):
        bars, (t5, M), ev = data[sym]
        d, b = int(r["d"]), int(r["b"])
        e = ev[(b, "long" if d == 1 else "short")]
        qid = f"e{a.round}-q{i:02d}"
        w0 = max(0, min(e["first"] - PAD_BEFORE, b - MIN_BARS + 1))
        win = bars[w0:b + 1]
        ext = (lambda q: bars[q]["h"]) if d == 1 else (lambda q: bars[q]["l"])
        tb = bars[b]["t"]
        i0 = int(np.searchsorted(t5, tb - 3600))
        j, p = int(r["j"]), int(r["p"])
        sl, swing = d * r["sl"], (M["h"][p] if d == 1 else M["l"][p])
        entry_bid = M["c"][j]
        tp = d * r["tp"]
        mul, u, dg = UNIT[sym]
        A = e["atr"]
        facts = (f"待ち {r['wait']:.0f}分（ブレイク足が閉じてから）。リスク {r['R'] * mul:.{dg}f}{u}＝{r['r_atr']:.2f}ATR"
                 f"（1時間足の ATR {A * mul:.{dg}f}{u}、スプレッドは R の {r['spread_r']:.0%}）。"
                 f"起点（SL）は AOI の線より{'下' if r['below'] else '上'}で、線から {abs(sl - e['L']) / A:.2f}ATR。入値は線から {abs(entry_bid - e['L']) / A:.2f}ATR 先。")
        m5 = dict(t=t5[i0:j + 1].tolist(), **{k: M[k][i0:j + 1].round(6).tolist() for k in "ohlc"},
                  b0=int(np.searchsorted(t5, tb)) - i0, b1=int(np.searchsorted(t5, tb + 3600)) - 1 - i0,
                  p=p - i0 if p >= i0 else -1, swing=float(swing), sl=float(sl), tp=float(tp), entry=float(entry_bid), line=float(e["L"]), side=d)
        items.append(dict(id=qid, sym=sym, t=[x["t"] for x in win], o=[x["o"] for x in win], h=[x["h"] for x in win],
                          l=[x["l"] for x in win], c=[x["c"] for x in win], zone=[e["L"], e["L"]], price=e["L"],
                          reacts=[dict(i=q - w0, p=ext(q)) for q in e["touches"]], touches=[], side=d, m5=m5, facts=facts))
        keys.append(dict(id=qid, pair=pid, sym=sym, b=b, dir="long" if d == 1 else "short", time_utc=e["time_utc"],
                         entry_time=pd.to_datetime(t5[j] + 300, unit="s", utc=True).strftime("%Y-%m-%d %H:%M"),
                         res=r["res"], net=round(r["net"], 3), r_atr=round(r["r_atr"], 3), wait=r["wait"], below=int(bool(r["below"])),
                         line=e["L"], entry=round(entry_bid, 6), sl=round(sl, 6), tp=round(tp, 6), atr=round(A, 6)))
    (out / f"round{a.round}_items.json").write_text(json.dumps(items, separators=(",", ":")))
    with open(f, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(keys[0]))
        w.writeheader()
        w.writerows(keys)
    page = (HERE / "template_entry.html").read_text()
    page = page.replace("/*TITLE*/", f"5分足で入るかの検討 第{a.round}回").replace("/*COL*/", f"entry_review_r{a.round}")
    page = page.replace("/*TAGS*/null", json.dumps(TAGS, ensure_ascii=False)).replace("/*ITEMS*/null", (out / f"round{a.round}_items.json").read_text())
    (out / f"round{a.round}.html").write_text(page)
    print(f"第{a.round}回: {len(items)}件（{len(items) // 2}組）")


if __name__ == "__main__":
    main()
