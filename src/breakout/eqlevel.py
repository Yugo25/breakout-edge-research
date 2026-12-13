"""Detection of 1-hour equal highs/lows (EQ levels) and their confirmed breaks.

The 1-hour side of method v1 (docs/algorithms/eq-break-method-v1.md §3). Written for
longs (a break above equal highs); shorts mirror the bars and run the same code.
A = ATR(14) one bar before the break bar; b = the break bar.

  pivot        : a bar whose value is >= each of the K bars to its left and >= each of
                 the K bars to its right (only bars before b count). line="wick" uses
                 highs, "body" uses the body top max(open, close), "both" uses both
  candidate L  : a pivot value within the N bars before b that is above
                 (close[b-1] - TOL*A) and below (close[b] - BRK*A)
  formation    : walking back from b-1, formation starts on the bar after the last close
                 above L + TOL*A (a bar that was above the level on a body basis); nothing
                 earlier is used. A wick through L does not end the formation: only a body
                 break invalidates a level
  touch        : a pivot inside the formation whose value is within L +/- TOL*A
  EQ condition : >= 2 touches, first and last touch >= SEP bars apart, and between
                 neighbouring touches at least one pullback with a low <= L - DEP*A
  break        : close[b] > L + BRK*A, and no earlier close in the formation is above L + BRK*A
  several L    : take the one with the most touches; on a tie, the lowest (closest to the prior price)
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

from .data import atr_series

Bar = dict[str, Any]
Visit = tuple[int, int, int, int]
SeriesPivots = list[tuple[np.ndarray, np.ndarray]]

P_EQ: dict[str, Any] = dict(line="both", k=5, n=160, tol=0.15, sep=2, dep=0.2, recent=50,
                            cluster=3, cluster_span=4, cross=True)


def mirror(bars: Sequence[Bar]) -> list[Bar]:
    """Bars mirrored around zero, so shorts can run through the long-side code."""
    return [dict(t=b["t"], o=-b["o"], h=-b["l"], l=-b["h"], c=-b["c"], v=b.get("v", 0)) for b in bars]


def _pivots(x: np.ndarray, k: int) -> np.ndarray:
    """Boolean mask of bars >= each of the k bars on both sides (only where k bars exist on the right)."""
    n = len(x)
    ok = np.zeros(n, bool)
    ok[k:n - k] = True
    for j in range(1, k + 1):
        ok[k:n - k] &= (x[k:n - k] >= x[k - j:n - k - j]) & (x[k:n - k] >= x[k + j:n - k + j])
    return ok


def visits(H: np.ndarray, Bt: np.ndarray, C: np.ndarray, start: int, b: int, L: float,
           tol: float, dep: float, O: np.ndarray | None = None) -> list[Visit]:
    """Count "visits" to level L (long-side form), scanning bars start .. b-1 from oldest.

    Returns the confirmed visits as (first touch bar, last touch bar, number of touch bars,
    number of those touching with the high).

    touch bar    : a bar whose high is in the band (L - tol .. L + tol), i.e. stopped by a
                   wick, or whose body top is in the band, i.e. stopped by the body. If the
                   body stopped in the band, the wick may pierce it.
    away bar     : a bar that closes at or below L - dep (that hour ended away from the level).
    clear bar    : a bar whose high does not reach the band (high < L - tol): that hour never
                   touched the level.
    visit start  : a touch bar preceded by an away bar (price came up from below). From the
                   second visit on, a clear bar after the previous touch is also required.
                   A run of adjacent bars that all keep touching is a single visit (v1.3; the
                   trader's feedback: bars merely lining up do not make an EQ).
    visit confirm: a bar after the visit's start becomes an away bar (price reached the level
                   and was pushed back by a 1-hour-sized move). A visit still open when the
                   break bar arrives (price only passed through) is not counted.
    A visit with no reaction bar is not counted either (v1.4). A reaction bar is a touch bar
    that is NOT "a bar whose previous bar also touched the band and whose high is lower than
    that bar's high". Bars that keep touching while making lower highs on the way down (wick
    tips in a decline) are not a reaction from price rising into the level and being pushed
    back (the trader's feedback: EURUSD 05-22 12:00 at 1.16068).
    Crossing move (v1.6; only when O is given): if the first bar of the formation opens above
    the band (on the break side), the move starting there came down through the level from
    above. Until one of the following happens, its bars are not counted as away bars (they
    are not evidence of price coming up from below):
      (a) a clear bar appears (price left the band once), or
      (b) the previous bar has the away-bar shape (close <= L - dep) and this bar's high is
          at or above the band bottom and at or above the previous high (price came back up
          from below with a higher high); a visit may start from this bar.
    (The trader's feedback: EURUSD 06-09 16:00 is an inside bar within a decline; 05-26 10:00
    is only a pause in a move that came from above.)
    """
    # an open visit is [first, last, touch bars, wick touches, has a reaction bar]
    out: list[list[Any]] = []
    cur: list[Any] | None = None
    armed, clear = False, True
    zone, top, thr = L - tol, L + tol, L - dep
    prev = False                                         # was the previous bar a touch bar?
    cross = O is not None and O[start] > top             # formation's first bar came from above the band (v1.6)
    for q in range(start, b):
        if cross and H[q] < zone:                        # (a) left the band once: the crossing move is over
            cross = False
        elif cross and q > start and H[q] >= zone and H[q] >= H[q - 1] and C[q - 1] <= thr:
            cross, armed = False, True                   # (b) after a bar closing below, back into the band with a higher high
        away = C[q] <= thr and not cross
        wick = zone <= H[q] <= top
        touch = wick or zone <= Bt[q] <= top
        react = touch and not (prev and H[q] < H[q - 1])   # lower highs while touching are not a reaction (v1.4)
        if cur is not None:                                # a visit has started but is not confirmed yet
            if touch:
                cur[1], cur[2], cur[3], cur[4] = q, cur[2] + 1, cur[3] + wick, cur[4] or react
            if away:
                if cur[4]:                                 # visits without a reaction bar are not counted
                    out.append(cur[:4])
                cur, armed = None, True
        elif armed and touch:
            if clear or not out:
                cur = [q, q, 1, int(wick), react]
            else:                                          # continuation of the previous visit (no clear bar in between)
                out[-1][1], out[-1][2], out[-1][3] = q, out[-1][2] + 1, out[-1][3] + wick
        elif away:
            armed = True
        if touch:
            clear = False
        elif H[q] < zone:
            clear = True
        prev = touch
    return [tuple(v) for v in out]  # type: ignore[misc]


def _arrays(bars: Sequence[Bar], p: dict[str, Any]) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, SeriesPivots]:
    """Arrays used by detection (H, Bt, C, O) and, per line type, (value series, pivot mask)."""
    H = np.array([b["h"] for b in bars])
    C = np.array([b["c"] for b in bars])
    O = np.array([b["o"] for b in bars])
    Bt = np.maximum(O, C)
    series = {"wick": [H], "body": [Bt], "both": [H, Bt]}[p["line"]]
    return H, Bt, C, O, [(x, _pivots(x, p["k"])) for x in series]


def break_at(H: np.ndarray, Bt: np.ndarray, C: np.ndarray, O: np.ndarray, sp: SeriesPivots,
             a: float | None, b: int, p: dict[str, Any]) -> dict[str, Any] | None:
    """If bar b is a confirmed break of an EQ level (long-side form), return that level as a dict, else None.

    a = ATR one bar before b. sp = the (value series, pivot mask) pairs from _arrays.
    Uses only values up to bar b (a pivot counts only if its k right-hand bars lie before b).
    Shared by the 1-hour detection (_events_long) and the 1-minute execution candidate eq17
    (exec_ltf, 2026-11-24).
    """
    k, N = p["k"], p["n"]
    if not a or b < 1 or C[b] <= C[b - 1]:
        return None
    tol, dep = p["tol"] * a, p["dep"] * a
    lo_v, hi_v = C[b - 1] - tol, C[b] - tol     # up to b-1 inside or below the band; b closes above it
    if hi_v <= lo_v:
        return None
    w0 = max(b - N, 0)
    cand: set[float] = set()                    # pivot values whose k right-hand bars end before b (up to b-1-k)
    for x, pv in sp:
        idx = np.nonzero(pv[w0:b - k])[0] + w0
        cand |= {float(x[q]) for q in idx if lo_v <= x[q] < hi_v}
    best: dict[str, Any] | None = None
    # From the lowest level (closest to the prior price). Prefer levels with >= 2 visits;
    # otherwise accept a single visit with >= 4 touch bars.
    for L in sorted(cand):
        over = np.nonzero(C[w0:b] > L + tol)[0]
        start = w0 + int(over[-1]) + 1 if len(over) else w0
        vs = visits(H, Bt, C, start, b, L, tol, dep, O if p.get("cross", True) else None)
        nt = sum(v[2] for v in vs)
        if (not vs
                or (len(vs) < 2 and (vs[0][2] < p["cluster"] or vs[0][1] - vs[0][0] < p["cluster_span"]))
                or vs[-1][1] - vs[0][0] < p["sep"]
                or b - vs[-1][1] > p["recent"]):
            continue
        if best is None or (len(vs) >= 2 and best["touches"] < 2):
            best = dict(b=b, L=L, atr=a, touches=len(vs), nt=nt, span=b - vs[0][0], first=vs[0][0], last=vs[-1][1],
                        gap=bool(O[b] > L + tol))    # gap: the break bar already opens above the band
    return best


def _events_long(bars: Sequence[Bar], atr: Sequence[float | None], p: dict[str, Any]) -> list[dict[str, Any]]:
    """All confirmed long-side EQ breaks in bar order."""
    H, Bt, C, O, sp = _arrays(bars, p)
    out = []
    for b in range(p["n"] + p["k"] + 15, len(bars)):
        e = break_at(H, Bt, C, O, sp, atr[b - 1], b, p)
        if e:
            out.append(e)
    return out


def detect(bars: Sequence[Bar], p: dict[str, Any] = P_EQ) -> tuple[list[dict[str, Any]], list[float | None]]:
    """Confirmed EQ-level breaks in time order, and the ATR series.

    Each event has b (break bar), dir, L (level), atr, touches and span (formation length in bars).
    """
    atr = atr_series(bars, 14)
    out = []
    for d, bs in ((1, bars), (-1, mirror(bars))):
        for e in _events_long(bs, atr, p):
            e["dir"] = "long" if d == 1 else "short"
            e["L"] *= d
            out.append(e)
    out.sort(key=lambda e: (e["b"], e["dir"]))
    return out, atr
