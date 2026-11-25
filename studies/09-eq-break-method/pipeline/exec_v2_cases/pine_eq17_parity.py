"""Check that the Pine port of the eq17 1m check (f_eq17 in tools/tradingview/archive/eq_break_v17_exec1m.pine and
eq_break_r6_exec1m.pine) agrees with eqlevel.break_at on Dukascopy 1m bars.
pine_f_eq17 below follows the Pine code line by line (array window = the last n+k+5 bars plus the bar b).
Run: python3 pine_eq17_parity.py [n_samples]
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from breakout.data import load_ltf_columns  # noqa: E402
from breakout.eqlevel import P_EQ, _pivots, break_at  # noqa: E402
from breakout.exec_ltf import atr_ltf  # noqa: E402


def pine_f_eq17(H, B, C, O, m, a, k, N, tolm, depm, sepb, recent, clu, cspan):
    b = m - 1
    best, bestF, bestV = None, -1, 0
    if a > 0 and b >= 1 and C[b] > C[b - 1]:
        tol, dep = tolm * a, depm * a
        lo, hi = C[b - 1] - tol, C[b] - tol
        if hi > lo:
            w0 = max(b - N, 0)
            cand = []
            for q in range(w0, b - k):
                if q >= k:
                    pkH = all(H[q] >= H[q - j] and H[q] >= H[q + j] for j in range(1, k + 1))
                    pkB = all(B[q] >= B[q - j] and B[q] >= B[q + j] for j in range(1, k + 1))
                    if pkH and lo <= H[q] < hi:
                        cand.append(H[q])
                    if pkB and lo <= B[q] < hi:
                        cand.append(B[q])
            cand.sort()
            prevL = None
            for L in cand:
                if bestV >= 2:
                    break
                if prevL is not None and L == prevL:
                    continue
                prevL = L
                start = w0
                for i in range(b - 1, w0 - 1, -1):
                    if C[i] > L + tol:
                        start = i + 1
                        break
                zone, top, thr = L - tol, L + tol, L - dep
                vF, vL, vC = [], [], []
                cF, cL, cC, cR = -1, -1, 0, False
                armed, clear, prev = False, True, False
                cross = O[start] > top
                for q in range(start, b):
                    hq = H[q]
                    if cross and hq < zone:
                        cross = False
                    elif cross and q > start and hq >= zone and hq >= H[q - 1] and C[q - 1] <= thr:
                        cross, armed = False, True
                    away = C[q] <= thr and not cross
                    wick = zone <= hq <= top
                    touch = wick or (zone <= B[q] <= top)
                    react = touch and not (prev and q > 0 and hq < H[max(q - 1, 0)])
                    if cF >= 0:
                        if touch:
                            cL, cC, cR = q, cC + 1, cR or react
                        if away:
                            if cR:
                                vF.append(cF); vL.append(cL); vC.append(cC)
                            cF, armed = -1, True
                    elif armed and touch:
                        if clear or not vF:
                            cF, cL, cC, cR = q, q, 1, react
                        else:
                            vL[-1] = q
                            vC[-1] += 1
                    elif away:
                        armed = True
                    if touch:
                        clear = False
                    elif hq < zone:
                        clear = True
                    prev = touch
                nv = len(vF)
                if nv > 0:
                    ok = (not (nv < 2 and (vC[0] < clu or vL[0] - vF[0] < cspan))) and vL[-1] - vF[0] >= sepb and b - vL[-1] <= recent
                    if ok and (best is None or (nv >= 2 and bestV < 2)):
                        best, bestF, bestV = L, vF[0], nv
    return best, bestF


if __name__ == "__main__":
    n_s = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    p = P_EQ
    for sym in ("XAUUSD", "EURUSD"):
        cols = load_ltf_columns(sym, "1m")
        t, O0, H0, L0, C0 = (np.asarray(cols[k], float) for k in ("t", "o", "h", "l", "c"))
        rng = np.random.default_rng(7)
        # sample a contiguous stretch and test every bar in it, both directions
        i0 = int(rng.integers(1000, len(C0) - n_s - 1000))
        ss = slice(i0 - 400, i0 + n_s)
        agree = hits = 0
        for d in (1, -1):
            O = d * O0[ss] if d == 1 else -O0[ss]
            H = H0[ss] if d == 1 else -L0[ss]
            L_ = L0[ss] if d == 1 else -H0[ss]
            C = C0[ss] if d == 1 else -C0[ss]
            B = np.maximum(O, C)
            sp = [(x, _pivots(x, p["k"])) for x in (H, B)]
            for j in range(400, len(C) - 1):
                a = atr_ltf(H, L_, C, j)
                e = break_at(H, B, C, O, sp, a, j, p)
                s = max(0, j - p["n"] - p["k"] - 5)
                m = j - s + 1
                bl, bf = pine_f_eq17(H[s:j + 1], B[s:j + 1], C[s:j + 1], O[s:j + 1], m, a, p["k"], p["n"], p["tol"],
                                     p["dep"], p["sep"], p["recent"], p["cluster"], p["cluster_span"])
                py = None if e is None else (e["L"], e["first"])
                pn = None if bl is None else (bl, s + bf)
                agree += py == pn
                hits += py is not None
                if py != pn:
                    print("MISMATCH", sym, d, j, py, pn)
        print(sym, "bars checked", 2 * (len(C) - 401), "breaks", hits, "agree", agree)
