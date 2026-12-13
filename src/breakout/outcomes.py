"""Trade outcomes for one event (or one random baseline bar).

Specification: docs/algorithms/outcome-rules.md. The price data are bid prices, so a
long enters at the ask (bid + spread) and exits at the bid; a short enters at the bid
and exits at the ask (bid + spread). Shorts are computed by flipping the ask bars
upside down and reusing the long-side formulas.
"""
from __future__ import annotations

from collections.abc import Sequence
from typing import Any

Bar = dict[str, Any]


def flip(x: Bar) -> Bar:
    """Bar mirrored around zero, so that a short can be computed with the long formulas."""
    return dict(t=x["t"], o=-x["o"], h=-x["l"], l=-x["h"], c=-x["c"])


def _ask(x: Bar, spread: float) -> Bar:
    """Ask bar built from a bid bar."""
    return dict(t=x["t"], o=x["o"] + spread, h=x["h"] + spread, l=x["l"] + spread, c=x["c"] + spread)


def _entry_sl_future(bars: Sequence[Bar], b: int, d: int, A: float, spread: float,
                     sl_extra_atr: float, horizon: int) -> tuple[float, float, list[Bar]]:
    """Entry, stop and the following bars, all expressed in long-side prices (rules §1)."""
    end = min(len(bars), b + 1 + horizon)
    if d == 1:
        # Long: enter at the ask, exit at the bid. Bars stay as bid.
        bb = bars[b]
        fut = list(bars[b + 1:end])
        entry = bb["c"] + spread
        sl = bb["l"] - (spread + sl_extra_atr * A)
    else:
        # Short: enter at the bid, exit at the ask. Flip the ask bars to reuse the long formulas.
        bb = flip(bars[b])                       # the stop is referenced to the break bar's (bid) high
        fut = [flip(_ask(x, spread)) for x in bars[b + 1:end]]
        entry = bb["c"]                          # flipped bid close = short entry
        sl = bb["l"] - (spread + sl_extra_atr * A)   # flipped "high + spread + 0.05 ATR"
    return entry, sl, fut


def hit_kr(bars: Sequence[Bar], b: int, d: int, A: float, spread: float, mult: float,
           sl_extra_atr: float = 0.05, horizon: int = 24) -> dict[str, Any] | None:
    """Does price reach +mult x R before the stop (§1)? (§2.1)

    Generalises trade_for's hit1R to any multiple and horizon.

    Returns dict(hit, net, risk_atr, resolved), or None if the risk is not positive:
      hit      : 1 if the target is reached (0 if the same bar also touches the stop)
      net      : P&L in R with the target fixed at mult x R; unresolved trades exit at the last close
      resolved : 1 if either the target or the stop was touched
    """
    entry, sl, fut = _entry_sl_future(bars, b, d, A, spread, sl_extra_atr, horizon)
    R = entry - sl
    if R <= 0 or not fut:
        return None
    tp = entry + mult * R
    for x in fut:
        if x["l"] <= sl:
            return dict(hit=0, net=-1.0, risk_atr=R / A, resolved=1)
        if x["h"] >= tp:
            return dict(hit=1, net=float(mult), risk_atr=R / A, resolved=1)
    return dict(hit=0, net=(fut[-1]["c"] - entry) / R, risk_atr=R / A, resolved=0)


def trade_for(bars: Sequence[Bar], b: int, d: int, A: float, spread: float,
              sl_extra_atr: float = 0.05, horizon: int = 20) -> dict[str, Any] | None:
    """Outcome of an event: break bar `b`, direction d (1 = long, -1 = short).

    Returns a dict, or None if the risk is not positive:
      hit1R, hit2R     : +1R / +2R reached before the stop (a bar touching both counts as a loss; expiry = 0)
      net_tp1, net_tp2 : P&L in R with the target fixed at 1R / 2R (expiry exits at the last close)
      reach_r          : best favourable excursion in R until the stop (at most `horizon` bars)
      adverse_r        : worst adverse excursion in R until +1R, the stop or expiry, whichever is first (capped at 1)
      bars_to_1r       : bars until +1R is reached (None if never)
      risk_atr         : R / ATR
    """
    entry, sl, fut = _entry_sl_future(bars, b, d, A, spread, sl_extra_atr, horizon)
    R = entry - sl
    out: dict[str, Any] = dict(risk_atr=R / A, hit1R=0, hit2R=0, net_tp1=None, net_tp2=None,
                               reach_r=0.0, adverse_r=0.0, bars_to_1r=None)
    if R <= 0 or not fut:
        return None

    def run(mult: int) -> tuple[int, float]:
        tp = entry + mult * R
        for x in fut:
            if x["l"] <= sl:
                return 0, -1.0
            if x["h"] >= tp:
                return 1, float(mult)
        return 0, (fut[-1]["c"] - entry) / R

    out["hit1R"], out["net_tp1"] = run(1)
    out["hit2R"], out["net_tp2"] = run(2)

    # Reach: highest high before the stop (the high of the bar that hits the stop is not counted)
    best = entry
    for x in fut:
        if x["l"] <= sl:
            break
        best = max(best, x["h"])
    out["reach_r"] = max(0.0, (best - entry) / R)

    # Adverse excursion until the first of +1R, stop or expiry
    worst = entry
    for k, x in enumerate(fut, 1):
        if x["l"] <= sl:
            worst = sl
            break
        worst = min(worst, x["l"])
        if x["h"] >= entry + R:
            out["bars_to_1r"] = k
            break
    out["adverse_r"] = min(1.0, (entry - worst) / R)
    return out


def extension_for(bars: Sequence[Bar], b: int, d: int, A: float, A_f: float, spread: float,
                  sl_extra_atr: float = 0.05, horizon: int = 24,
                  fixed_denial: float | None = None) -> dict[str, Any] | None:
    """Extension after the break (research plan v0.7, docs/algorithms/outcome-rules.md §3).

    A is ATR(14) at the decision time (used for the stop buffer); A_f is the yardstick
    ATR over the level's formation time. With fixed_denial=None the break is denied when
    the break bar is negated (the §1 stop); with a number k the denial line is fixed at
    entry - k x A_f.

    Returns a dict, or None if the setup is degenerate:
      ext                : highest point before denial minus entry, in A_f (0 if negative);
                           the high of the denying bar is not counted
      ext_hit1, ext_hit2 : +1 / +2 A_f reached before denial (0 if the same bar also denies)
      denied             : denied within `horizon` bars
      dist               : distance from entry to the denial line, in A_f
    """
    end = min(len(bars), b + 1 + horizon)
    if d == 1:
        bb = bars[b]
        fut = list(bars[b + 1:end])
        entry = bb["c"] + spread
        line = bb["l"] - (spread + sl_extra_atr * A)
    else:
        bb = flip(bars[b])
        fut = [flip(_ask(x, spread)) for x in bars[b + 1:end]]
        entry = bb["c"]
        line = bb["l"] - (spread + sl_extra_atr * A)
    if fixed_denial is not None:
        line = entry - fixed_denial * A_f
    if A_f <= 0 or entry - line <= 0 or not fut:
        return None
    out: dict[str, Any] = dict(ext=0.0, ext_hit1=0, ext_hit2=0, denied=0, dist=(entry - line) / A_f)
    best = entry
    for x in fut:
        if x["l"] <= line:
            out["denied"] = 1
            break
        best = max(best, x["h"])
        if x["h"] >= entry + A_f:
            out["ext_hit1"] = 1
        if x["h"] >= entry + 2 * A_f:
            out["ext_hit2"] = 1
    out["ext"] = max(0.0, (best - entry) / A_f)
    return out
