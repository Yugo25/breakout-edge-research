"""本人の日経の検証（cases_nikkei.py）と、機械の検出・1分足の執行を突き合わせる。出力：studies/09-eq-break-method/results/cases_nikkei.out

データは Dukascopy の JPN.IDX/JPY（1h と 1分足）。本人のチャートは Spreadex なので、価格は数十ポイントずれる。
MAY（保留期間）は 1h の検出だけを比べ、執行の成果は出さない。NOV（探索期間）は執行まで比べる。
使い方: python3 studies/09-eq-break-method/pipeline/check_nikkei.py
"""
import os
import datetime as dt
import gzip
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).parent))
from breakout import eqlevel as E  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from breakout.data import load_bars  # noqa: E402
from cases_nikkei import MAY, NOV  # noqa: E402

NY = ZoneInfo("America/New_York")
SPREAD = 10.0


def main():
    bars = load_bars(ROOT / "data/ohlcv-1h-dukascopy/JPNIDXJPY.json")
    m = json.load(gzip.open(ROOT / "data/ohlcv-1m-dukascopy/JPNIDXJPY.json.gz"))["bars"]
    m = {k: np.array(m[k], float) for k in "tohlc"}
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    ev, _ = E.detect(bars)
    at = {(bars[e["b"]]["t"] + 3600, e["dir"]): e for e in ev}
    f = lambda t: dt.datetime.fromtimestamp(t, NY).strftime("%m-%d %H:%M")  # noqa: E731
    ts = lambda s: int(dt.datetime.fromisoformat(s).replace(tzinfo=NY).timestamp())  # noqa: E731
    L = ["# 日経：本人の検証と機械の突き合わせ", "",
         f"規則：eqlevel {json.dumps(E.P_EQ, ensure_ascii=False)}。価格は Dukascopy（本人のチャートは Spreadex で、数十ポイントずれる）。時刻は NY。", "",
         "## 2026-05-20〜22（v1 のインジケーターへの指摘。保留期間なので 1h の検出だけ）", "",
         "| 事例 | 確定 | 本人の水準 | 本人の判定 | 機械（修正後） | 一致 |", "|---|---|---|---|---|---|"]
    for cid, t0s, d, lv, verdict, note in MAY:
        e = at.get((ts(t0s), d))
        mm = f"検出：水準 {e['L']:.0f}・タッチ {e['touches']}・最初のタッチ {f(bars[e['first']]['t'])}" if e else "検出なし"
        ok = "○" if (e is not None) == (verdict == "ok") else "△"
        if e and verdict == "ng":
            ok = "△ 別の水準で検出（本人の確認が要る）"
        L.append(f"| {cid} | {t0s[5:]} | {lv} | {'捉えるべき' if verdict == 'ok' else '不適切'}：{note} | {mm} | {ok} |")
    L += ["", "## 2026-11-02〜13（探索期間。1分足の執行まで）", "",
          "| 事例 | 確定 | 本人 | 機械：1h | 機械：1分足の執行 |", "|---|---|---|---|---|"]
    hit = 0
    for cid, t0s, d, lv, res, wait, en, sl, tp, note in NOV:
        t0 = ts(t0s)
        e = at.get((t0, d))
        me = {"W": "勝ち", "BE": "建値", "N": "入らず"}[res] + (f"：入 {en}（{wait}分）・SL {sl}・TP {tp}" if en else "") + (f"。{note}" if note else "")
        if e is None:
            L.append(f"| {cid} | {t0s[5:]} {d} | 水準 {lv}。{me} | 検出なし | — |")
            continue
        hit += 1
        s = 1 if d == "long" else -1
        O, H, L_, C = X.orient(m["o"], m["h"], m["l"], m["c"], s)
        o1, hh, ll, cc = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], s)
        lvls = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], s)
        r = X.simulate(m["t"], O, H, L_, C, 1, dict(tb=bars[e["b"]]["t"], L=s * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"]), lvls, SPREAD, s, X.P_EXEC)
        if r["skip"]:
            x = "見送り：" + r["skip"] + (f"（入 {s * r['entry']:.0f}・SL {s * r['sl']:.0f}・TP {s * r['tp']:.0f}・RR {r['rr']:.2f}）" if "tp" in r else "")
        else:
            x = f"入 {s * r['entry']:.0f}（{r['wait']:.0f}分）・SL {s * r['sl']:.0f}（{r['sl_type']}）・TP {s * r['tp']:.0f}（{r['tp_type']}）→ {r['res']}（{r['net']:+.2f}R）"
        L.append(f"| {cid} | {t0s[5:]} {d} | 水準 {lv}。{me} | 水準 {e['L']:.0f}・タッチ {e['touches']}・{f(bars[e['first']]['t'])} から | {x} |")
    L += ["", f"1h の検出：{hit}/{len(NOV)} 件で、本人と同じ足・同じ向きの確定ブレイク。"]
    out = Path(os.environ.get("METHOD_V1_OUT") or ROOT / "studies/09-eq-break-method/results") / "cases_nikkei.out"   # 設定を試すとき（trial.py）は別の場所へ
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
