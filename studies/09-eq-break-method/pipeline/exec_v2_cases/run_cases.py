"""Compare v2 and the v1.7 approximation with the user's decisions
(Notion "11/15-11/21 検証", 7 cases with OANDA 1m data).
Run: python3 run_cases.py   (expects data/*.json next to this file)
Index 75 of every window is the first 1m bar after the 1h close (t0).
"""
import json
import numpy as np
from exec1m import v2, v17

IC = 75
CASES = [
    # name, file, dir, rough 1h ATR for v1.7 (read from the 1h charts), spread,
    # 1h TP the user used (None = not shown), user: line, entry minute, SL, decision
    ("C1 USDJPY 11-16 01:00 売り", "c01_usdjpy.json", -1, 0.12, 0.010, 159.317,
     "159.378", "+10", "159.501", "見送り RR 0.44"),
    ("C2 SPX 11-16 09:00 売り", "c02_spx.json", -1, 15.0, 0.5, None,
     "7516.6", "(+30)", "-", "見送り 09:30 の急変"),
    ("C3 US30 11-16 10:00 売り", "c03_us30.json", -1, 120.0, 2.0, None,
     "52072 (FXCM)", "+10", "52124 (FXCM)", "見送り RR 0.55"),
    ("C4 USDJPY 11-16 22:00 売り", "c04_usdjpy.json", -1, 0.10, 0.010, 159.313,
     "159.357", "+14", "159.410", "見送り RR"),
    ("C5 XAUUSD 11-17 15:00 売り", "c05_xau.json", -1, 8.0, 0.25, None,
     "3843.6 (実体)", "-", "-", "抜けず"),
    ("C6 AUDUSD 11-17 21:00 売り", "c06_aud.json", -1, 0.0007, 0.00012, None,
     "0.67225", "(+48)", "-", "タイムアウト"),
    ("C9 SPX 11-19 12:00 売り", "c09_spx.json", -1, 20.0, 0.5, None,
     "7207", "-", "-", "抜けず"),
]


def load(f):
    d = json.load(open("data/" + f))
    return {k: np.array(d[k], float) for k in "ohlc"}


if __name__ == "__main__":
    for name, f, d, A, s, tp, uline, uent, usl, udec in CASES:
        b = load(f)
        r2 = v2(b, d, IC, s, tp)
        r17 = v17(b, d, IC, A, s)
        print(f"\n{name}\n  本人   : 線 {uline}  入る {uent}  SL {usl}  {udec}")
        if r17:
            print(f"  v1.7近似: 線 {r17['line']:.6g}  タッチ {r17['first']:+d}..{r17['last']:+d}分  "
                  f"入る {r17['wait']:+d}分 @ {r17['entry']:.6g}  SL {r17['sl']:.6g}")
        else:
            print("  v1.7近似: 30分以内に入らない")
        if r2["entry_i"] is not None:
            rr = f"  RR {r2['rr']:.2f}" if "rr" in r2 else ""
            print(f"  v2     : 線 {r2['line']:.6g}  タッチ {r2['first']:+d}..{r2['last']:+d}分 "
                  f"({r2['n_visit']}回の反発)  入る {r2['wait']:+d}分 @ {r2['entry']:.6g}  "
                  f"SL {r2['sl']:.6g}  足の幅 {r2['bar_range_a']:.1f}a{rr}  -> {r2['decision']}")
        else:
            ex = (f"  線 {r2['line']:.6g}  タッチ {r2['first']:+d}..{r2['last']:+d}分"
                  if "line" in r2 else "")
            print(f"  v2     : {r2['decision']}{ex}")
