# 使い方: リポジトリの最上位で python3 tools/mt5/port_check/check_detect.py
"""EA の DetectEQ（MQL5）を1行ずつ Python に写し、eqlevel.detect と全足で比べる。"""
import sys
from pathlib import Path
sys.path.insert(0, "src")
from breakout import eqlevel as E
from breakout.data import load_bars, atr_series
P = E.P_EQ
K, N, TOL, SEP, REC, DEP, CLN, CLS = P["k"], P["n"], P["tol"], P["sep"], P["recent"], P["dep"], P["cluster"], P["cluster_span"]

def detect_ea(hi, bt, op, cl, a):
    if a <= 0 or cl[0] <= cl[1]: return None
    tol, dep = TOL * a, DEP * a
    loV, hiV = cl[1] - tol, cl[0] - tol
    if hiV <= loV: return None
    cand = []
    for i in range(K + 1, N + 1):
        pw = pb = True
        for j in range(1, K + 1):
            if hi[i] < hi[i + j] or hi[i] < hi[i - j]: pw = False
            if bt[i] < bt[i + j] or bt[i] < bt[i - j]: pb = False
        if pw and loV <= hi[i] < hiV: cand.append(hi[i])
        if pb and loV <= bt[i] < hiV: cand.append(bt[i])
    cand.sort()
    best = None
    for L in cand:
        S0 = N
        for i in range(1, N + 1):
            if cl[i] > L + tol: S0 = i - 1; break
        if S0 < 1: continue
        zone, top, thr = L - tol, L + tol, L - dep
        armed, clr, prevT, cR = False, True, False, False
        cross = P.get("cross", True) and op[S0] > top
        cF = cL = cN = nV = firstOff = lastOff = v1N = 0
        for i in range(S0, 0, -1):
            if cross and hi[i] < zone: cross = False
            elif cross and i < S0 and hi[i] >= zone and hi[i] >= hi[i + 1] and cl[i + 1] <= thr: cross = False; armed = True
            away = cl[i] <= thr and not cross
            touch = (zone <= hi[i] <= top) or (zone <= bt[i] <= top)
            react = touch and not (prevT and hi[i] < hi[i + 1])
            if cF != 0:
                if touch: cL = i; cN += 1; cR = cR or react
                if away:
                    if cR:
                        nV += 1
                        if firstOff == 0: firstOff = cF
                        lastOff = cL
                        if nV == 1: v1N = cN
                    cF = 0; armed = True
            elif armed and touch:
                if clr or nV == 0: cF = cL = i; cN = 1; cR = react
                else:
                    lastOff = i
                    if nV == 1: v1N += 1
            elif away: armed = True
            if touch: clr = False
            elif hi[i] < zone: clr = True
            prevT = touch
        okV = nV >= 2 or (nV == 1 and v1N >= CLN and firstOff - lastOff >= CLS)
        if okV and firstOff - lastOff >= SEP and lastOff <= REC:
            if best is None or (nV >= 2 and best[1] < 2): best = (L, nV, firstOff, lastOff)
            if best[1] >= 2: break
    if best is None: return None
    return best + (op[0] > best[0] + tol,)

for sym in ["EURUSD", "XAUUSD"]:
    bars = load_bars(Path(f"data/ohlcv-1h-dukascopy/{sym}.json"))
    ev, atr = E.detect(bars)
    py = {(e["b"], e["dir"]): e for e in ev}
    ea = {}
    for b in range(N + K + 20, len(bars)):
        a = atr[b - 1]
        if not a: continue
        seq = bars[max(0, b - N - K - 5):b + 1][::-1]
        for d, name in ((1, "long"), (-1, "short")):
            if d == 1:
                hi = [x["h"] for x in seq]; bt = [max(x["o"], x["c"]) for x in seq]; op = [x["o"] for x in seq]; cl = [x["c"] for x in seq]
            else:
                hi = [-x["l"] for x in seq]; bt = [-min(x["o"], x["c"]) for x in seq]; op = [-x["o"] for x in seq]; cl = [-x["c"] for x in seq]
            r = detect_ea(hi, bt, op, cl, a)
            if r: ea[(b, name)] = r
    keys = set(py) | set(ea)
    bad = [k for k in keys if k not in py or k not in ea or abs(d_ := (py[k]["L"] - (ea[k][0] if k[1] == "long" else -ea[k][0]))) > 1e-9
           or py[k]["touches"] != ea[k][1] or py[k]["gap"] != ea[k][4] or py[k]["first"] != k[0] - ea[k][2] or py[k]["last"] != k[0] - ea[k][3]]
    print(sym, "Python", len(py), "EA", len(ea), "mismatch", len(bad), sorted(bad)[:5])
