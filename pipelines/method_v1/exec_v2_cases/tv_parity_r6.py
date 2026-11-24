"""TradingView のインジケーター「EQ Break R6 / exec eq17」（tools/tradingview/eq_break_r6_exec1m.pine）が、
Python（eqrebound・exec_ltf）と同じ判定をしているかを、OANDA:XAUUSD の実際の事象で突き合わせる（2026-11-24）。
足：data/tv_r6_xau_2026-11.json（TradingView から取った OANDA の 1m・1h）。TradingView 側の値：インジケーターの検証用の記録（log_*）。
1分足の執行は eq17 と v1.7 の2つ（入力「1分足の執行」）。TP は 1h の水準を全部そろえていないので比べない（入る足・入値・SL を比べる）。
Run: python3 tv_parity_r6.py
"""
import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "src"))
from breakout import eqrebound as R  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402

NY = ZoneInfo("America/New_York")
# TradingView の記録（2026-11-24 に取得）：確定時刻 t0、向き、1h の線、eq17 の (入値, SL)、v1.7 の (入値, SL) か見送りの理由
TV = [
    ("ev1", 1794186000, 1, 4077.585, (4111.42, 4101.708678571428), (4111.42, 4102.87)),
    ("ev2", 1794794400, -1, 3870.0, (3865.58, 3879.030107142857), (3865.58, 3880.69)),
    ("ev3", 1795399200, 1, 3586.91, (3586.18, 3582.436857142857), "タイムアウト"),
]
TV_1H_LINES = {1794186000: 4077.585, 1794254400: 4127.395, 1794322800: 4041.89, 1794794400: 3870.0,
               1794924000: 3851.49, 1795399200: 3586.91, 1795528800: 3617.135}
SPREAD = 0.35


def main():
    D = json.load(open(HERE / "data/tv_r6_xau_2026-11.json"))
    h1 = {k: np.array(D["h1"][k], float) for k in "tohlc"}
    A1 = R._atr(h1["h"], h1["l"], h1["c"])
    # 1) 1h の検出：同じ OANDA の 1h 足に eqrebound を通し、TradingView が記録した線と比べる（足は 11-06 からなので、それより前のスイングは見えない）
    bars = [dict(t=int(h1["t"][i]), o=h1["o"][i], h=h1["h"][i], l=h1["l"][i], c=h1["c"][i]) for i in range(len(h1["t"]))]
    ev, _ = R.detect(bars)
    py = {int(h1["t"][e["b"]]) + 3600: (e["dir"], round(e["L"], 3)) for e in ev}
    print("1h の線（確定時刻 NY：TradingView／Python）")
    for t0, L in TV_1H_LINES.items():
        print(f"  {datetime.fromtimestamp(t0, NY):%m-%d %H:%M}  {L:.3f} ／ {py.get(t0, '（なし）')}")
    # 2) 1分足の執行
    ok_all = True
    for name, t0, d, L, tv_eq17, tv_v17 in TV:
        m = D["m1_" + name]
        t = np.array(m["t"], float)
        O, H, L_, C = X.orient(*(np.array(m[k], float) for k in "ohlc"), d)
        b = int(np.searchsorted(h1["t"], t0 - 3600))       # 1h のブレイク足
        lb = h1["l"][b] if d == 1 else -h1["h"][b]
        e = dict(tb=t0 - 3600, L=d * L, A=float(A1[b - 1]), Lb=lb, gap=False)
        print(f"\n{name} {datetime.fromtimestamp(t0, NY):%m-%d %H:%M} {'買い' if d == 1 else '売り'} 線 {L}（1分足 {len(t)}本、確定前 {int((t < t0).sum())}本）")
        for struct, tv in (("eq17", tv_eq17), ("v17", tv_v17)):
            p = dict(X.P_EXEC, struct=struct, ny_block=None, skip_gap=False, rr_min=0.0, tp_mode="next", tp_cap=3.0)
            r = X.simulate(t, O, H, L_, C, 1, e, (np.array([]), np.array([])), SPREAD, d, p)
            if r.get("skip") and "entry" not in r:
                got = r["skip"]
                same = got == tv
                print(f"  {struct:4s} Python：{got}　TradingView：{tv}　{'一致' if same else '違う'}")
            else:
                en, sl = d * r["entry"], d * r["sl"]
                same = isinstance(tv, tuple) and abs(en - tv[0]) < 1e-6 and abs(sl - tv[1]) < 1e-6
                when = datetime.fromtimestamp(t[r["j"]], NY).strftime("%H:%M")
                print(f"  {struct:4s} Python：{when} 入値 {en:.3f} SL {sl:.4f}　TradingView：{tv}　{'一致' if same else '違う'}")
            ok_all &= same
    return ok_all


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
