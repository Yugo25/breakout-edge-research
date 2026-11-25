"""1m execution after a confirmed 1h EQ break  --  candidate v2 (2026-11-22)

Built from the user's 11 records in Notion "11/15-11/21 検証" (OANDA 1m data
for the 7 cases where it could be fetched).  The 1h line detection and the 1h
break (v1.7 / EQ Break R6 v1.1) are NOT touched; this module only replaces the
1m part (rulebook v1.7 §5 T1-T6 and §6 S1/S2).

Two engines:
  v2()   : the candidate.  All 1m distances are in 1m ATR(14) units (a).
  v17()  : an approximation of rulebook v1.7 §5-6 for comparison (T6 omitted,
           needs a 1h ATR `A` from outside).  Not the repo implementation.

Conventions
  bars : dict of numpy arrays o,h,l,c (1m, OANDA feed)
  d    : +1 long (EQ highs broken upward), -1 short (EQ lows broken downward)
  ic   : index of the first 1m bar after the 1h close (t0)
  s    : spread in price units
Internally prices are mirrored so the code is written once for the short side.
"""
import numpy as np


# ----------------------------------------------------------------------------
# helpers
# ----------------------------------------------------------------------------
def mirror(b, d):
    if d < 0:
        return b
    return {"o": -b["o"], "c": -b["c"], "h": -b["l"], "l": -b["h"]}


def unmirror(x, d):
    return x if d < 0 else -x


def atr(b, i, n=14):
    """ATR(n) of the bars before i (i excluded)."""
    h, l, c = b["h"], b["l"], b["c"]
    j = np.arange(max(1, i - n), i)
    tr = np.maximum(h[j] - l[j], np.maximum(abs(h[j] - c[j - 1]), abs(l[j] - c[j - 1])))
    return float(tr.mean())


# ----------------------------------------------------------------------------
# v2 candidate
# ----------------------------------------------------------------------------
P2 = dict(
    pre=30,        # M1  the line may be built from this many minutes before t0
    tol=0.6,       # M2  touch band above the floor (x a)
    piv=1,         # M3  a visit = 1-bar fractal low inside the band (ties allowed)
    bounce=1.0,    # M3  rebound between two visits (x a)
    min_span=3,    # M3  first->last touch distance in bars (decision No.35)
    post=True,     # M4  re-test after t0: a rebound >= bounce peaking at/after t0, then a touch
    wait=30,       # M5  trigger must come within this many minutes after t0
    burst=5.0,     # X8  skip if the trigger bar's range > burst x a
    sl_piv=2,      # S   SL origin = most recent 2-bar fractal high before the trigger
    sl_buf=0.3,    # S   SL = origin + spread + sl_buf x a
    sl_min_s=4,    # X5  SL distance must be >= sl_min_s x spread (as v1.7)
    rr_min=1.1,    # X6  RR to the 1h TP must be >= rr_min (v1.7: 1.0)
)


def find_structure(b, ic, t, a, P):
    """The 1m Equal Lows visible at the close of bar t-1 (short space), or None.

    M1 floor x  = lowest low from t0-pre up to t-1 (the range edge).
    M2 touches  = bars after the last pre-close close below x whose low <= x+tol.
    M3 visits   = 1-bar fractal lows among the touches, separated by a rebound
                  >= bounce on the bars between them; need >= 2 visits and the
                  first->last touch >= min_span bars.  A lone low is not a line.
    M4 re-test  = after t0 price rebounded >= bounce and touched the band again.
    """
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    if t <= ic:
        return None
    lo = max(1, ic - P["pre"])
    x = l[lo:t].min()
    tol = P["tol"] * a
    k = lo - 1
    for i in range(lo, ic):
        if c[i] < x or l[i] < x - tol:
            k = i
    tch = [i for i in range(k + 1, t) if l[i] <= x + tol]
    if len(tch) < 2 or tch[-1] - tch[0] < P["min_span"]:
        return None
    n = P["piv"]
    sw = [i for i in tch if i - n >= 0 and i + n < t
          and l[i] <= l[i - n:i].min() and l[i] <= l[i + 1:i + n + 1].min()]
    vis = []
    for i in sw:
        if not vis or h[vis[-1][-1] + 1:i].max(initial=-np.inf) >= x + P["bounce"] * a:
            vis.append([i])
        else:
            vis[-1].append(i)
    if len(vis) < 2:
        return None
    if P["post"]:
        if not any(h[p] >= x + P["bounce"] * a and any(q > p for q in tch) for p in range(ic, t)):
            return None
    return dict(x=x, touch=tch, visits=vis)


def v2(bars, d, ic, s, tp=None, P=P2):
    """Run the 1m execution for one confirmed 1h break.

    tp : the 1h TP level (nearest 1h level in the trade direction, already
         reduced by the margin as in rulebook §7).  None = do not check RR.
    Returns a dict with `decision` in {trade, timeout, no structure, burst,
    SL too close, RR short} and the details.
    """
    b = mirror(bars, d)
    h, l, c = b["h"], b["l"], b["c"]
    last = None
    for t in range(ic, min(ic + P["wait"], len(c))):
        a = atr(b, t)
        st = find_structure(b, ic, t, a, P)
        if st is None:
            continue
        last = (t, st)
        if c[t] >= st["x"]:          # M5 trigger: first close beyond the floor
            continue
        res = dict(entry_i=t, wait=t - ic, a=a, line=unmirror(st["x"], d),
                   entry=unmirror(c[t], d), first=st["touch"][0] - ic,
                   last=st["touch"][-1] - ic, n_touch=len(st["touch"]),
                   n_visit=len(st["visits"]), bar_range_a=(h[t] - l[t]) / a)
        # SL: most recent confirmed fractal high before the trigger
        m = P["sl_piv"]
        org = None
        for j in range(t - m, st["touch"][0], -1):
            if h[j] >= h[j - m:j].max() and h[j] >= h[j + 1:j + m + 1].max():
                org = h[j]
                break
        if org is None:
            org = h[st["touch"][-1]:t + 1].max()
        sl = org + s + P["sl_buf"] * a
        res["sl"] = unmirror(sl, d)
        risk = sl - c[t]
        if tp is not None:
            res["rr"] = abs(res["entry"] - tp) / risk
        if (h[t] - l[t]) > P["burst"] * a:
            res["decision"] = "burst"
        elif risk < P["sl_min_s"] * s:
            res["decision"] = "SL too close"
        elif tp is not None and res["rr"] < P["rr_min"]:
            res["decision"] = "RR short"
        else:
            res["decision"] = "trade"
        return res
    if last is None:
        return dict(decision="no structure", entry_i=None)
    t, st = last
    return dict(decision="timeout", entry_i=None, line=unmirror(st["x"], d),
                first=st["touch"][0] - ic, last=st["touch"][-1] - ic,
                n_touch=len(st["touch"]), n_visit=len(st["visits"]))


# ----------------------------------------------------------------------------
# v1.7 approximation (rulebook §5-6, mirrored for shorts; T6 omitted)
# ----------------------------------------------------------------------------
def v17(bars, d, ic, A, s, wait=30, look=90, w_k=0.10, D_k=0.15, shelf=15, gap=3):
    b = mirror(bars, d)
    o, h, l, c = b["o"], b["h"], b["l"], b["c"]
    bb = np.minimum(o, c)
    w, D = max(s, w_k * A), D_k * A
    for t in range(ic, min(ic + wait, len(c))):
        r0 = max(0, t - look)
        rng = np.arange(r0, t)
        cands = sorted({l[i] for i in rng if i > 0 and l[i] <= c[i - 1]})
        for x in cands:
            below = [i for i in rng if c[i] < x - D]
            k = below[-1] if below else r0 - 1
            if below and t - k < shelf:
                continue
            form = np.arange(k + 1, t)
            if len(form) < 2:
                continue
            tch = [i for i in form if (x <= l[i] <= x + w) or (x <= bb[i] <= x + w and l[i] < x)]
            if len(tch) < 2 or tch[-1] - tch[0] < gap:
                continue
            if h[tch[0] + 1:tch[-1]].max(initial=-np.inf) < x + D:
                continue
            tight = [i for i in form if x <= l[i] <= x + w / 2]
            if len(tight) < 2 or tight[-1] - tight[0] < gap:
                continue
            if c[t] < x:
                clusters, cur = [], [tch[0]]
                for i in tch[1:]:
                    if all(l[j] <= x + w for j in range(cur[-1] + 1, i)):
                        cur.append(i)
                    else:
                        clusters.append(cur)
                        cur = [i]
                clusters.append(cur)
                start = (clusters[-2][-1] + 1) if len(clusters) > 1 else tch[0] + 1
                sl = h[start:t + 1].max() + s
                how = "S1"
                if sl - c[t] < 4 * s:
                    sl = max(x, h[ic - 1:t + 1].max()) + s
                    how = "S2"
                return dict(entry_i=t, wait=t - ic, line=unmirror(x, d), entry=unmirror(c[t], d),
                            sl=unmirror(sl, d), sl_how=how, first=tch[0] - ic, last=tch[-1] - ic)
            break
    return None
