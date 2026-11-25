"""本人の XAUUSD の指摘（cases_gold_may.py）と、機械の検出・1分足の執行を突き合わせる。出力：studies/09-eq-break-method/results/cases_gold_may.out

データは Dukascopy の XAUUSD（1h と 1分足）。本人のチャートは OANDA で、0.3 ドルほどずれる。
保留期間なので、入る足・水準・SL・TP と見送りの理由だけを比べ、成果（Net R）は出さない。
使い方: python3 studies/09-eq-break-method/pipeline/check_gold_may.py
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

NY = ZoneInfo("America/New_York")


def run_cases(sym, spread, cases, force, title, out_name, digits=1):
    """事例の一覧（cases）を、Dukascopy の sym の 1h・1分足で機械に通し、本人の判断と並べて studies/09-eq-break-method/results/<out_name> に書く。"""
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    m = json.load(gzip.open(ROOT / f"data/ohlcv-1m-dukascopy/{sym}.json.gz"))["bars"]
    m = {k: np.array(m[k], float) for k in "tohlc"}
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    ev, atr = E.detect(bars)
    at = {(bars[e["b"]]["t"], e["dir"]): e for e in ev}
    idx = {b["t"]: i for i, b in enumerate(bars)}
    f = lambda t, s="%m-%d %H:%M": dt.datetime.fromtimestamp(int(t), NY).strftime(s)  # noqa: E731
    ts = lambda s: int(dt.datetime.fromisoformat(s).replace(tzinfo=NY).timestamp())  # noqa: E731
    px = lambda v: f"{v:.{digits}f}"  # noqa: E731
    L = [title, "",
         f"規則：eqlevel {json.dumps(E.P_EQ, ensure_ascii=False)}。価格は Dukascopy（本人のチャートは OANDA で少しずれる）。時刻は NY。",
         "保留期間なので、成果（Net R）は出さない。", "",
         "| 事例 | ブレイク足 | 本人の指摘 | 機械：1h | 機械：1分足 | 一致 |", "|---|---|---|---|---|---|"]
    ok = 0
    for cid, tbs, d, kind, want, lv, note in cases:
        tb = ts(tbs)
        e = at.get((tb, d))
        s = 1 if d == "long" else -1
        one = f"水準 {px(e['L'])}・訪問 {e['touches']}・{f(bars[e['first']]['t'])} から" + ("・窓" if e["gap"] else "") if e else "検出なし"
        x, got = "—", "nodetect"
        forced = False
        if e is None and cid in force:      # Dukascopy では 1h の線が出ない事例。本人の画面の 1h の水準で執行だけ確かめる
            b = idx[tb]
            e = dict(b=b, L=force[cid], atr=atr[b - 1], gap=False)
            forced = True
            one += f"（執行は本人の画面の 1h の線 {force[cid]} で確認）"
        if e is not None:
            got = "detect"
            O, H, L_, C = X.orient(m["o"], m["h"], m["l"], m["c"], s)
            ll = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], s)[2]
            lvls = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], s)
            r = X.simulate(m["t"], O, H, L_, C, 1, dict(tb=tb, L=s * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"]), lvls, spread, s, X.P_EXEC)
            if r["skip"]:
                x = "見送り：" + r["skip"] + (f"（{f(tb + 3600 + r['wait'] * 60 - 60, '%H:%M')} の足・線 {px(s * r['eq'])}・入 {px(s * r['entry'])}・SL {px(s * r['sl'])}・TP {px(s * r['tp'])}・RR {r['rr']:.2f}）" if "tp" in r else "")
                got = "skip:" + r["skip"]
            else:
                x = f"{f(m['t'][r['j']], '%H:%M')} の足で入る（{r['wait']:.0f}分）・線 {px(s * r['eq'])}・入 {px(s * r['entry'])}・SL {px(s * r['sl'])}（{r['sl_type']}）・TP {px(s * r['tp'])}（{r['tp_type']}）・RR {r['rr']:.2f}"
                got = "entry:" + f(m["t"][r["j"]], "%H:%M")
        if want.startswith("entry:") and got.startswith("entry:"):
            hm = lambda v: int(v[6:8]) * 60 + int(v[9:11])  # noqa: E731
            hit = abs(hm(want) - hm(got)) <= 2
        elif want == "detect":
            hit = got != "nodetect" and not forced and abs(e["L"] - lv) <= 0.15 * e["atr"]
        else:
            hit = got == want
        ok += hit
        L.append(f"| {cid} | {tbs[5:]} {d} | {note}（本人の水準 {lv}） | {one} | {x} | {'○' if hit else '△'} |")
    L += ["", f"一致：{ok}/{len(cases)} 件。"]
    out = Path(os.environ.get("METHOD_V1_OUT") or ROOT / "studies/09-eq-break-method/results") / out_name   # 設定を試すとき（trial.py）は別の場所へ
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


def main():
    from cases_gold_may import CASES, FORCE_1H
    run_cases("XAUUSD", 0.35, CASES, FORCE_1H, "# XAUUSD 2026-05-20〜28：本人の指摘（EQ break v1.2 検証）と機械の突き合わせ", "cases_gold_may.out")


if __name__ == "__main__":
    main()
