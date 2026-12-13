"""1-hour equal highs/lows built from rebound swings (rebound-v6) and their confirmed breaks.

This is the 1-hour detection of EQ Break R6 v1.1. It is a step-by-step port (2026-11-24)
of the trader's TradingView script "EQ Break R6 (rebound v6 + 1-minute execution)",
TradingView version 2.0, which matches the 1-hour part of
`tools/tradingview/eq_break_r6_exec1m.pine`. The original Python from 2026-11-18 was never
committed, so it was rebuilt from the Pine script. Rules: docs/algorithms/eq-rebound.md.
Cross-check: studies/09-eq-break-method/pipeline/r6_check.py compares against the list of
OANDA:EURUSD 1h detections produced by the original code.

Bars are processed one at a time as they close (the decision at bar b uses only data up to
bar b). Written for upside breaks; downside breaks flip the sign of prices and reuse the code.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import numpy as np

Bar = dict[str, Any]
Line = tuple[float, float, "_Sw", "_Sw"]          # (line, bottom of the cluster, first swing, second swing)

P_REB6: dict[str, Any] = dict(
    k=2,        # pivot: bars on each side (high or body top >= that many bars on both sides)
    wm=0.85,    # max wick x ATR (a bar whose wick extends beyond its body top by more is not a swing)
    os=0.12,    # max gap between the swing bar's body and the line x ATR
    y=0.9,      # came up from below: a low >= y x ATR under the line within the previous ml bars
    ml=6,
    m=12,       # bars to look for the rebound
    x=0.8,      # rebound: closes fall back >= x x ATR without a close above the line
    x2=0.3,     # small rebound: closes fall back >= x2 x ATR, and
    H=5,        #   the next close above the line comes H or more bars later
    g=0.35,     # clustering: max gap to the neighbouring swing x ATR
    w=0.5,      # max distance from the line (top of the cluster) x ATR
    sp=5,       # min bars between the two swings
    gmax=60,    # max bars between the two swings
    yL=1.45,    # first swing: a low >= yL x ATR under the line within the previous 12 bars
    HL=5,       # first swing: the next close above the line comes HL or more bars later
    age=48,     # max bars from the last swing to the break
    n=160,      # max bars a swing is remembered
    lock=12,    # after a break, skip same-direction breaks for this many bars unless price returns inside the line
    gapA=0.15,  # gap: the break bar opens beyond the line by more than gapA x ATR
)
EPS = 0.05
GAP_S = 6 * 3600       # weekend-gap bar: starts more than 6 hours after the previous bar


class _Sw:
    """A swing candidate: bar p, line value v, ATR a, body top, rise into it (yl), highest later closes (mx, mx4), lowest close (mn), rebound bar r."""

    __slots__ = ("p", "v", "a", "body", "yl", "mx", "mn", "mx4", "r", "nxt")

    def __init__(self, p: int, v: float, a: float, body: float, yl: float, mx: float, mx4: float) -> None:
        self.p, self.v, self.a, self.body, self.yl, self.mx, self.mx4 = p, v, a, body, yl, mx, mx4
        self.mn: float = 1e18
        self.r: int | None = None
        self.nxt = p + 1


def _atr(H: np.ndarray, L: np.ndarray, C: np.ndarray, n: int = 14) -> np.ndarray:
    """ATR(14) as a simple mean of true ranges (TradingView's ta.sma(ta.tr(true), 14)); the first bar's true range is high - low."""
    tr = np.empty(len(C))
    tr[0] = H[0] - L[0]
    tr[1:] = np.maximum(H[1:] - L[1:], np.maximum(abs(H[1:] - C[:-1]), abs(L[1:] - C[:-1])))
    out = np.full(len(C), np.nan)
    cs = np.cumsum(tr)
    out[n - 1:] = (cs[n - 1:] - np.concatenate([[0.0], cs[:-n]])) / n
    return out


def _run(t: np.ndarray, O: np.ndarray, H: np.ndarray, L: np.ndarray, C: np.ndarray, A: np.ndarray,
         p: dict[str, Any], lines: list[tuple[int, float, float, int, int]] | None = None,
         ) -> list[tuple[int, float, int, int, float]]:
    """Confirmed breaks on direction-aligned (long-form) series: (b, line, first swing, second swing, cluster bottom).

    If `lines` is a list, every bar b appends the EQ lines that hold with data up to b-1, as
    (b, line, cluster bottom, first, second), regardless of bar b's close: the state just
    before the break decision. Added 2026-12-06 for RP-012; the list of breaks is unchanged.
    """
    k = p["k"]
    G = np.zeros(len(C), bool)
    G[1:] = (t[1:] - t[:-1]) > GAP_S
    B = np.where(G, C, np.maximum(O, C))                    # body top (close only for the weekend-gap bar)
    pend: list[_Sw] = []
    act: list[_Sw] = []
    out: list[tuple[int, float, int, int, float]] = []
    lb: int | None = None
    ll: float | None = None
    for b in range(len(C)):
        # 1) swing candidate at bar pp = b - k
        pp = b - k
        if pp >= k + 1 and A[pp - 1] > 0:
            a_ = A[pp - 1]
            hp, bp = H[pp], B[pp]
            pkH = all(H[pp - j] <= hp and H[pp + j] <= hp for j in range(1, k + 1))
            pkB = all(B[pp - j] <= bp and B[pp + j] <= bp for j in range(1, k + 1))
            if pkH or pkB:
                i0 = pp if G[pp] else pp - 1
                i1 = pp + 1 if G[pp + 1] else pp + 2
                v = B[i0:i1].max()
                mnl = L[max(pp - p["ml"], 0):pp + 1].min()
                if hp - bp <= p["wm"] * a_ and v - bp <= p["os"] * a_ and mnl <= v - p["y"] * a_:
                    mn12 = L[max(pp - 12, 0):pp + 1].min()
                    mx = C[pp + 1:b].max() if k >= 2 else -1e18
                    seg4 = C[pp + 1:min(b, pp + p["HL"])]
                    mx4 = seg4.max() if (k >= 2 and len(seg4)) else -1e18
                    pend.append(_Sw(pp, v, a_, bp, (v - mn12) / a_, mx, mx4))
        # 2) wait for the rebound to be confirmed
        keep = []
        for s in pend:
            dead = False
            for q in range(s.nxt, b + 1):
                if q > s.p + p["m"]:
                    dead = True
                    break
                cq = C[q]
                if cq > s.v + EPS * s.a:
                    dead = True
                    break
                s.mn = min(s.mn, cq)
                if cq <= s.v - p["x"] * s.a or (q >= s.p + p["H"] - 1 and s.mn <= s.v - p["x2"] * s.a):
                    s.r = q
                    break
            s.nxt = b + 1
            if s.r is not None:
                act.append(s)
            elif not dead:
                keep.append(s)
        pend = keep
        # 3) drop swings that are no longer usable, then test for a break
        Ab = A[b - 1] if b >= 1 else np.nan
        if not np.isnan(Ab):
            act = [s for s in act if not (s.r is not None and s.r < b and (b - s.p > p["n"] or s.mx > s.v + 0.3 * max(Ab, s.a)))]
            if lines is not None:
                for top, bot, pa, pe in _pairs(act, b, C, Ab, None, p):
                    lines.append((b, top, bot, pa.p, pe.p))
            if b >= 1 and C[b] > C[b - 1]:
                best = None
                for r in _pairs(act, b, C, Ab, True, p):
                    if best is None or r[0] < best[0]:
                        best = r
                if best is not None:
                    locked = False
                    if p["lock"] > 0 and lb is not None and ll is not None and b - lb <= p["lock"]:
                        back = any(C[z] < ll for z in range(lb + 1, b))
                        locked = not back
                    if not locked:
                        lb, ll = b, best[0]
                        out.append((b, best[0], best[2].p, best[3].p, best[1]))
                        act = [s for s in act if s.p not in (best[2].p, best[3].p)]
        # 4) fold this bar's close into each swing's highest later close
        c0 = C[b]
        for s in act + pend:
            if b > s.p:
                s.mx = max(s.mx, c0)
                if b <= s.p + p["HL"] - 1:
                    s.mx4 = max(s.mx4, c0)
    return out


def _pairs(act: list[_Sw], b: int, C: np.ndarray, A: float, need_break: bool | None,
           p: dict[str, Any]) -> list[Line]:
    """Equal-level candidates, one per cluster: (line, cluster bottom, first swing, second swing).

    need_break=True keeps only lines that bar b closes above; None ignores bar b's close
    (lines holding with data up to b-1, for active_lines).
    """
    live = sorted([s for s in act if s.r is not None and s.r < b], key=lambda s: s.v)
    out: list[Line] = []
    nl = len(live)
    if nl < 2:
        return out
    c0, c1 = C[b], C[b - 1]
    st = 0
    for j in range(1, nl + 1):
        if j == nl or live[j].v - live[j - 1].v > p["g"] * A:
            if j - st >= 2:
                top = live[j - 1].v
                if need_break is None:
                    okb = True
                else:
                    okb = (c0 > top and c1 <= top + 0.3 * A) if need_break else c0 <= top + EPS * A
                if okb:
                    mem = [s for s in live[st:j] if top - s.v <= p["w"] * A]
                    bot = min([top] + [s.v for s in mem])
                    mem.sort(key=lambda s: s.p)
                    pa: _Sw | None = None
                    pe: _Sw | None = None
                    pg: float | None = None
                    for u, a in enumerate(mem):
                        if a.yl >= p["yL"] and a.mx4 <= a.v + EPS * a.a and a.mx <= top + EPS * A and u + 1 <= len(mem) - 1:
                            for e in mem[u + 1:]:
                                dp = e.p - a.p
                                if p["sp"] <= dp <= p["gmax"] and a.r is not None and a.r <= e.p and b - e.p <= p["age"]:
                                    gap = abs(a.body - e.body)
                                    if pg is None or gap <= pg:
                                        pa, pe, pg = a, e, gap
                    if pa is not None and pe is not None:
                        out.append((top, bot, pa, pe))
            st = j
    return out


def detect(bars: Sequence[Bar], p: dict[str, Any] = P_REB6) -> tuple[list[dict[str, Any]], np.ndarray]:
    """Confirmed breaks in time order, and the ATR array.

    Each event is dict(b, dir, L, atr, gap, s1, s2, touches, span, first, last): b = break bar,
    L = line (actual price), atr = ATR(14) one bar before the break, gap = the break bar opened
    beyond the line by more than gapA x ATR, s1/s2 = the two swing bars. The same keys as
    eqlevel.detect events are included (touches = 2, span = break bar - first swing).
    """
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    A = _atr(H, L, C)
    ev: list[dict[str, Any]] = []
    for d, name in ((1, "long"), (-1, "short")):
        o, h, l_, c = (O, H, L, C) if d == 1 else (-O, -L, -H, -C)
        for b, top, s1, s2, bot in _run(t, o, h, l_, c, A, p):
            Lv = d * top
            gap = bool(O[b] > Lv + p["gapA"] * A[b - 1]) if d == 1 else bool(O[b] < Lv - p["gapA"] * A[b - 1])
            ev.append(dict(b=b, dir=name, L=Lv, atr=float(A[b - 1]), gap=gap, s1=s1, s2=s2, bot=d * bot,
                           touches=2, span=b - s1, first=s1, last=s2))
    ev.sort(key=lambda e: (e["b"], e["dir"]))
    return ev, A


def active_lines(bars: Sequence[Bar], p: dict[str, Any] = P_REB6) -> list[dict[str, Any]]:
    """R6 EQ lines that hold at each bar b using data up to b-1 (the state just before the break
    decision; bar b's high, low and close are not used).

    Returns dict(b, dir, L, bot, s1, s2, atr): dir="long" is an equal high (line above),
    "short" an equal low (line below); atr = ATR(14) one bar before b. Collected inside the same
    pass as detect, so every confirmed break's line appears at that bar. Added 2026-12-06 for
    RP-012 (reversal after a sweep); detect's output is unchanged.
    """
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    A = _atr(H, L, C)
    out: list[dict[str, Any]] = []
    for d, name in ((1, "long"), (-1, "short")):
        o, h, l_, c = (O, H, L, C) if d == 1 else (-O, -L, -H, -C)
        acc: list[tuple[int, float, float, int, int]] = []
        _run(t, o, h, l_, c, A, p, lines=acc)
        for b, top, bot, s1, s2 in acc:
            out.append(dict(b=b, dir=name, L=d * top, bot=d * bot, s1=s1, s2=s2, atr=float(A[b - 1])))
    out.sort(key=lambda e: (e["b"], e["dir"], e["L"]))
    return out
