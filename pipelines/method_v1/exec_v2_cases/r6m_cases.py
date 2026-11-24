"""r6m（1分足に R6 v1.1 の 1h 検出〔eqrebound〕を当てる執行）を、11月の7件に当てる。
Run: python3 r6m_cases.py   (expects data/*.json next to this file)
Index 75 of every window is the first 1m bar after the 1h close. The windows start 75 minutes before the close,
so the detector sees 75 bars of history (the exploration runs warm up for 200 bars).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from breakout import eqrebound as R  # noqa: E402
from breakout.exec_ltf import atr_ltf  # noqa: E402
from run_cases import CASES, IC, load  # noqa: E402

WIN = 30


def first_break(b, d):
    O, H, L_, C = (b["o"], b["h"], b["l"], b["c"]) if d == 1 else (-b["o"], -b["l"], -b["h"], -b["c"])
    t = np.arange(len(C)) * 60.0
    for j, top, s1, s2, _ in R._run(t, O, H, L_, C, R._atr(H, L_, C), R.P_REB6):
        if IC <= j < IC + WIN:
            a = atr_ltf(H, L_, C, j)
            return dict(j=j, line=d * top, s1=s1 - IC, s2=s2 - IC, close=d * C[j], range_a=(H[j] - L_[j]) / a)
    return None


if __name__ == "__main__":
    for name, f, d, A, s, tp, uline, uent, usl, udec in CASES:
        r = first_break(load(f), d)
        print(f"\n{name}\n  本人 : 線 {uline}  入る {uent}  {udec}")
        if r:
            print(f"  r6m  : 線 {r['line']:.6g}  スイング {r['s1']:+d}・{r['s2']:+d}分  入る {r['j'] - IC:+d}分 @ {r['close']:.6g}  足の幅 {r['range_a']:.1f}a")
        else:
            print("  r6m  : 30分以内に1分足の R6 ブレイクなし")
