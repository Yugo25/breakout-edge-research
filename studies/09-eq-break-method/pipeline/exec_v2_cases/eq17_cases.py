"""eq17（1分足に v1.7 の EQ 検出を当てる執行）を、11月の7件に当てる。
Run: python3 eq17_cases.py   (expects data/*.json next to this file)
Index 75 of every window is the first 1m bar after the 1h close (t0). The windows start 75 minutes
before the close, so the 1m detector sees at most 75 bars of history (P_EQ n=160 is cut short).
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from breakout.eqlevel import P_EQ, _pivots, break_at  # noqa: E402
from breakout.exec_ltf import atr_ltf  # noqa: E402
from run_cases import CASES, IC, load  # noqa: E402

WIN = 30


def first_break(b, d):
    O, H, L_, C = (d * b[k] if d == 1 else -b[k2] for k, k2 in (("o", "o"), ("h", "l"), ("l", "h"), ("c", "c")))
    Bt = np.maximum(O, C)
    sp = [(x, _pivots(x, P_EQ["k"])) for x in (H, Bt)]
    for j in range(IC, min(IC + WIN, len(C))):
        a = atr_ltf(H, L_, C, j)
        e = break_at(H, Bt, C, O, sp, a, j, P_EQ)
        if e:
            return dict(j=j, line=d * e["L"], first=e["first"] - IC, last=e["last"] - IC, touches=e["touches"],
                        close=d * C[j], range_a=(H[j] - L_[j]) / a)
    return None


if __name__ == "__main__":
    for name, f, d, A, s, tp, uline, uent, usl, udec in CASES:
        r = first_break(load(f), d)
        print(f"\n{name}\n  本人 : 線 {uline}  入る {uent}  {udec}")
        if r:
            print(f"  eq17 : 線 {r['line']:.6g}  訪問 {r['touches']}回（{r['first']:+d}..{r['last']:+d}分）  "
                  f"入る {r['j'] - IC:+d}分 @ {r['close']:.6g}  足の幅 {r['range_a']:.1f}a")
        else:
            print("  eq17 : 30分以内に1分足の EQ ブレイクなし")
