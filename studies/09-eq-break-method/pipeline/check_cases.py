"""本人の手動検証17件と、機械の検出・執行を突き合わせる（OANDA の 1h・5分足。data/ohlcv-oanda-2026-11/ は 11-06 まで）。

1分足のデータがないので、執行は5分足の近似。使い方: python3 studies/09-eq-break-method/pipeline/check_cases.py
出力: studies/09-eq-break-method/results/cases.out
"""
import os
import calendar
import datetime as dt
import gzip
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/09-eq-break-method/pipeline"))
from breakout import eqlevel as E  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from cases import CASES  # noqa: E402

SPREAD = {"EURUSD": 0.00008, "USDJPY": 0.008, "XAUUSD": 0.35, "SPX500USD": 0.5}
PIP = {"EURUSD": 0.0001, "USDJPY": 0.01, "XAUUSD": 1.0, "SPX500USD": 1.0}


def load(sym, tf):
    b = json.load(gzip.open(ROOT / f"data/ohlcv-oanda-2026-11/{sym}_{tf}.json.gz"))["bars"]
    return {k: np.array(b[k], float) for k in "tohlc"}


def ts(s):
    return calendar.timegm(dt.datetime.strptime(s, "%Y-%m-%d %H:%M").timetuple()) + 5 * 3600


def main():
    lines = []
    say = lambda s="": (lines.append(s), print(s))  # noqa: E731
    say("# 手動検証17件と機械の突き合わせ（OANDA、1h の検出＝eqlevel 既定、執行＝exec_ltf 既定を5分足で近似）")
    say("| 事例 | 本人 | 1h 検出（同じ足・同じ向き） | 水準の差 | 機械の執行（5分足） | 本人の入値・SL・RR |")
    say("|---|---|---|---|---|---|")
    hit = n = 0
    for cid, sym, close_ny, dr, Lh, res, wait, en, sl, tp in CASES:
        h1 = load(sym, "1h")
        bars = [dict(t=h1["t"][i], o=h1["o"][i], h=h1["h"][i], l=h1["l"][i], c=h1["c"][i]) for i in range(len(h1["t"]))]
        if ts(close_ny) > bars[-1]["t"] + 3600:
            say(f"| {cid} | {res} | （データなし：11-06 より後） | | | |")
            continue
        n += 1
        ev, atr = E.detect(bars)
        m = [e for e in ev if bars[e["b"]]["t"] + 3600 == ts(close_ny) and e["dir"] == dr]
        mine = "" if en is None else f"{en:g}／SL {abs(en - sl) / PIP[sym]:.1f}／RR {abs(tp - en) / abs(en - sl):.2f}"
        if not m:
            say(f"| {cid} | {res} | なし | | | {mine} |")
            continue
        hit += 1
        e = m[0]
        d = 1 if dr == "long" else -1
        m5 = load(sym, "5m")
        O, H, L_, C = X.orient(m5["o"], m5["h"], m5["l"], m5["c"], d)
        o1, hh, ll, cc = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], d)
        lv = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], d)
        ev1 = dict(tb=bars[e["b"]]["t"], L=d * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"])
        r = X.simulate(m5["t"], O, H, L_, C, 5, ev1, lv, SPREAD[sym], d, dict(X.P_EXEC, ny_block=None))
        if r is None:
            ex = "5分足なし"
        elif r["skip"]:
            ex = "見送り：" + r["skip"] + (f"（RR {r['rr']:.2f}、直近の水準まで）" if r["skip"] == "RR不足" else "")
        else:
            ex = f"{d * r['entry']:g}（{r['wait']:.0f}分）／SL {r['R'] / PIP[sym]:.1f}（{r['sl_type']}）／RR {r['rr']:.2f} → {r['res']} {r['net']:+.2f}R"
        say(f"| {cid} | {res} | あり（タッチ {e['touches']}・形成 {e['span']}本） | {abs(e['L'] - Lh) / e['atr']:.2f}A | {ex} | {mine} |")
    say(f"\n1h の検出：{hit}/{n} 件で、本人と同じ足・同じ向きの確定ブレイク。")
    out = Path(os.environ.get("METHOD_V1_OUT") or ROOT / "studies/09-eq-break-method/results")   # 設定を試すとき（trial.py）は別の場所へ
    out.mkdir(parents=True, exist_ok=True)
    (out / "cases.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
