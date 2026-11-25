# 使い方: リポジトリの最上位で python3 tools/mt5/port_check/check_exec.py
"""EA の Step（MQL5）を Python に写し、exec_ltf.simulate と事象ごとに比べる（入る足・SL・TP・見送りの理由）。
TP の候補は両方に同じもの（exec_ltf.tp_levels）を渡し、執行の部分だけを比べる。入値は Python と同じく終値（買いは＋スプレッド）。"""
import sys, json, gzip, datetime as dt
from pathlib import Path
import numpy as np
sys.path.insert(0, "src")
from breakout import eqlevel as E, exec_ltf as X
from breakout.data import load_bars
from breakout.splits import split_of
P = X.P_EXEC
SPREAD = {"XAUUSD": 0.35, "EURUSD": 0.00008}

def step_ea(t, o, h, l, c, ev, piv, eql, spread, d):
    """1件の事象を EA の Step と同じ順で進める（買いの形に向きをそろえた配列）。"""
    A, Lv, Lb, tb = ev["A"], ev["L"], ev["Lb"], ev["tb"]
    t0 = tb + 3600
    if ev["gap"]: return ("窓",)
    if 12 <= X.ny_hour(t0) < 17: return ("時間帯",)
    buf = spread; rmin = 4 * spread
    i_start = int(np.searchsorted(t, t0))
    seen = False
    for jj in range(i_start, len(t)):
        if t[jj] >= t0 + 30 * 60: return ("タイムアウト" if seen else "構造なし",)
        if l[jj] < Lb: return ("否定",)
        tLo = t0 - 90 * 60
        i0 = jj
        while i0 > 0 and t[i0 - 1] >= tLo: i0 -= 1
        n = jj - i0
        rtIdx = -1
        q = jj - 1
        while q >= 0 and t[q] >= t0:
            if l[q] <= Lv + 0.15 * A: rtIdx = q; break
            q -= 1
        bw = max(spread, 0.10 * A); depth = 0.15 * A; sep = P["sep_min"]; form = P["form_min"]
        found = False
        if n >= 3:
            wH, wL, wC = h[i0:jj], l[i0:jj], c[i0:jj]; wB = np.maximum(o[i0:jj], c[i0:jj])
            ref = max(Lv, wC[n - 1])
            sH = np.sort(wH)
            for p in range(n - 1, -1, -1):
                L = sH[p]
                if L < ref: break
                if p < n - 1 and L == sH[p + 1]: continue
                if p == 0 or sH[p - 1] < L - bw / 2: continue
                start = 0
                for i in range(n - 1, -1, -1):
                    if wC[i] > L + depth: start = i + 1; break
                if start > 0 and n - start < form: continue
                if start > n - 1: continue
                zone = L - bw
                tF = tL = eF = eL = og = lastT = -1; nT = nE = 0; clr = False; mn = mnAt = 0.0
                for i in range(start, n):
                    hh, bb = wH[i], wB[i]
                    touch = (zone <= hh <= L) or (zone <= bb <= L)
                    if tF >= 0: mn = min(mn, wL[i])
                    if touch:
                        if tF < 0: tF = i; mn = wL[i]
                        if clr and lastT >= 0: og = lastT
                        clr = False; lastT = tL = i; nT += 1; mnAt = mn
                        if L - bw / 2 <= hh <= L:
                            if eF < 0: eF = i
                            eL = i; nE += 1
                    elif hh < zone and tF >= 0: clr = True
                fresh = rtIdx < 0 or (eL >= 0 and i0 + eL >= rtIdx)
                if nT >= 2 and tL - tF >= sep and mnAt <= L - depth and nE >= 2 and eL - eF >= sep and fresh:
                    lvl, b1, org = L, i0 + tF, i0 + (og if og >= 0 else tF); found = True; break
        if not found: continue
        seen = True
        if c[jj] <= lvl: continue
        entry = c[jj] + (spread if d == 1 else 0.0)
        p0 = org + 1
        s1 = l[jj]
        for q in range(p0, jj): s1 = min(s1, l[q])
        sl = s1 - buf
        if entry - sl < rmin:
            pk, best = -1, -np.inf
            for q in range(0, jj):
                if t[q] < tb or t[q] >= t0: continue
                if h[q] > best: best, pk = h[q], q
            s2 = l[jj]
            if pk >= 0:
                for q in range(pk, jj): s2 = min(s2, l[q])
            sl = min(Lv, s2) - buf
            if entry - sl < rmin: return ("SL近すぎ",)
        R = entry - sl
        up = [v for v in piv if v > entry and not (P.get("tp_near_struct") and v <= lvl + bw)]
        eqv = [v for v in eql if v > entry and (v - buf - entry) / R >= 1.0]
        up = sorted(up + eqv)
        if not up: tp = entry + 2 * R
        else:
            nr = up[0]
            tp = entry + 2 * R if (nr - buf - entry) / R > 3.5 else nr - buf
        rr = (tp - entry) / R
        if rr < 1.0: return ("RR不足", jj)
        return ("", jj, round(sl, 6), round(tp, 6))
    return None

for sym in ["XAUUSD", "EURUSD"]:
    bars = load_bars(Path(f"data/ohlcv-1h-dukascopy/{sym}.json"))
    m = json.load(gzip.open(f"data/ohlcv-1m-dukascopy/{sym}.json.gz"))["bars"]
    m = {k: np.array(m[k], float) for k in "tohlc"}
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    ev, atr = E.detect(bars)
    same = diff = 0; ex = []
    t1 = m["t"][0]
    for e in ev:
        tb = bars[e["b"]]["t"]
        if tb < t1 + 86400 * 5 or split_of(bars, e["b"], 25) != "explore": continue
        s = 1 if e["dir"] == "long" else -1
        O, H, L_, C = X.orient(m["o"], m["h"], m["l"], m["c"], s)
        ll = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], s)[2]
        piv, eql = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], s)
        evd = dict(tb=tb, L=s * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"])
        rp = X.simulate(m["t"], O, H, L_, C, 1, evd, (piv, eql), SPREAD[sym], s, P)
        lo = int(np.searchsorted(m["t"], tb - 3 * 3600)); hi = int(np.searchsorted(m["t"], tb + 3 * 3600))
        re = step_ea(m["t"][lo:hi], O[lo:hi], H[lo:hi], L_[lo:hi], C[lo:hi], evd, list(piv), list(eql), SPREAD[sym], s)
        if rp is None or re is None: continue
        a = (rp["skip"],) if rp["skip"] and rp["skip"] != "RR不足" else ((rp["skip"], rp.get("j", None)) if rp["skip"] else ("", rp["j"], round(rp["sl"], 6), round(rp["tp"], 6)))
        if rp["skip"] == "RR不足": a = ("RR不足",)
        b = (re[0],) if re[0] in ("RR不足",) else (re if re[0] == "" else re)
        if re[0] == "": b = ("", re[1] + lo, re[2], re[3])
        if a == b: same += 1
        else:
            diff += 1
            if len(ex) < 5: ex.append((dt.datetime.utcfromtimestamp(tb).isoformat(), e["dir"], a, b))
    print(sym, "same", same, "diff", diff)
    for x in ex: print("  ", x)
