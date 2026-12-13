"""Break-bar measures and covariates (docs/algorithms/features.md)."""
from __future__ import annotations

import datetime as dt
import math
from collections.abc import Sequence
from typing import Any
from zoneinfo import ZoneInfo

Bar = dict[str, Any]

NY = ZoneInfo("America/New_York")
ATR_LEVEL_LOOK = 100      # ATR level = current ATR(14) / mean ATR(14) over the previous 100 bars


def session_of(ts: int) -> str:
    """Five trading sessions by New York clock hour."""
    h = dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).hour
    if 17 <= h < 20:
        return "1_ny_close"      # after the New York close
    if h >= 20 or h < 3:
        return "2_asia"
    if h < 8:
        return "3_london"
    if h < 12:
        return "4_ny_am"         # New York morning, overlapping London
    return "5_ny_pm"


def weekday_ny(ts: int) -> int:
    """Weekday (Monday = 0) on the New York clock."""
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).weekday()


def atr_level(atr: Sequence[float | None], b: int) -> float | None:
    """ATR at the decision time of break bar b (bar b-1), divided by the mean of the previous ATR_LEVEL_LOOK values."""
    prev = [a for a in atr[max(0, b - 1 - ATR_LEVEL_LOOK):b - 1] if a]
    cur = atr[b - 1]
    return cur / (sum(prev) / len(prev)) if prev and cur is not None else None


def touch_features(bars: Sequence[Bar], touch_bars: Sequence[int], d: int,
                   zone_top: float, zone_bot: float) -> dict[str, float | None]:
    """Candidate third indicators of level quality (features.md §3.1), written for longs; shorts are mirrored.

    t_reject_close : share of touching bars that closed short of the zone (below its bottom, for a long)
    t_dwell        : mean length (bars) of runs of consecutive touching bars
    t_wick         : mean of (wick on the zone side / bar range) over touching bars (zero-range bars excluded)
    """
    if not touch_bars:
        return dict(t_reject_close=None, t_dwell=None, t_wick=None)
    near = zone_bot if d == 1 else zone_top
    reject = [bars[q]["c"] < near if d == 1 else bars[q]["c"] > near for q in touch_bars]
    runs: list[int] = []
    run = 1
    for prev, q in zip(touch_bars, touch_bars[1:]):
        if q == prev + 1:
            run += 1
        else:
            runs.append(run)
            run = 1
    runs.append(run)
    wicks: list[float] = []
    for q in touch_bars:
        x = bars[q]
        rng = x["h"] - x["l"]
        if rng > 0:
            w = (x["h"] - max(x["o"], x["c"])) if d == 1 else (min(x["o"], x["c"]) - x["l"])
            wicks.append(w / rng)
    return dict(t_reject_close=sum(reject) / len(reject), t_dwell=sum(runs) / len(runs),
                t_wick=(sum(wicks) / len(wicks)) if wicks else None)


def atr_window(bars: Sequence[Bar], start: int, end: int) -> float | None:
    """Mean true range over bars start..end inclusive; the ATR over a level's formation time (features.md §3.2)."""
    trs: list[float] = []
    for i in range(max(start, 1), end + 1):
        p, x = bars[i - 1], bars[i]
        trs.append(max(x["h"] - x["l"], abs(x["h"] - p["c"]), abs(x["l"] - p["c"])))
    return sum(trs) / len(trs) if trs else None


def core_density(reactions: Sequence[dict[str, Any]], zone_bot: float, zone_top: float,
                 A: float) -> float | None:
    """Standard deviation of the reaction prices inside the zone, divided by ATR(14) (features.md §3.2)."""
    p = [r["price"] for r in reactions if zone_bot <= r["price"] <= zone_top]
    if len(p) < 2:
        return None
    m = sum(p) / len(p)
    return float((sum((x - m) ** 2 for x in p) / len(p)) ** 0.5 / A)


def bar_shape(x: Bar, d: int, A: float) -> dict[str, float] | None:
    """Shape of the break bar (RP-002 §4), written for longs; shorts are mirrored.

    wick_brk : wick in the break direction / range (upper wick for a long, lower for a short)
    wick_opp : opposite wick / range
    body_r   : body / range (wick_brk + wick_opp + body_r = 1)
    size     : range / ATR(14)
    against  : 1 if the body points against the break (a bearish bar breaking upward)
    Returns None for a zero-range bar.
    """
    rng = x["h"] - x["l"]
    if rng <= 0:
        return None
    top, bot = max(x["o"], x["c"]), min(x["o"], x["c"])
    up, lo = x["h"] - top, bot - x["l"]
    wb, wo = (up, lo) if d == 1 else (lo, up)
    return dict(wick_brk=wb / rng, wick_opp=wo / rng, body_r=(top - bot) / rng, size=rng / A,
                against=int((x["c"] - x["o"]) * d < 0))


def breakbar(x: Bar, d: int, edge: float, A: float) -> dict[str, float]:
    """Three break-bar measures, aligned to the long side. `edge` is the edge of the broken level.

    bb_body_atr        : body size / ATR
    bb_wick_ratio      : wick in the break direction (upper wick for a long) / bar range
    bb_penetration_atr : (close - level edge) / ATR
    """
    rng = x["h"] - x["l"]
    wick = (x["h"] - max(x["o"], x["c"])) if d == 1 else (min(x["o"], x["c"]) - x["l"])
    return dict(bb_body_atr=abs(x["c"] - x["o"]) / A,
                bb_wick_ratio=(wick / rng) if rng > 0 else 0.0,
                bb_penetration_atr=d * (x["c"] - edge) / A)


# RP-004 §4.8: break-bar shape score. The weights were fitted to the trader's own judgments
# ("will this break follow through?", the first 140 unseen cases of rounds 1-5); no outcome
# data were used. Refit: studies/04-rp004-break-quality/pipeline/fit_quality_score.py
# -> studies/04-rp004-break-quality/results/quality_score.json
QUALITY_COEF = dict(const=-0.56, log_ratio=1.516, log_body_atr=-0.524)
QUALITY_FLOOR = 0.02


def break_quality(x: Bar, d: int, A: float, zone_price: float) -> dict[str, float] | None:
    """Shape score of break bar x: estimated probability that the trader would call it a
    "won't follow through" shape (0-1; higher = less likely to follow through).

    ratio = wick in the break direction (ATR) / close's penetration beyond the level price (ATR);
    body = |close - open| (ATR).
    logit = const + log_ratio * log(max(ratio, 0.02)) + log_body_atr * log(max(body, 0.02)).
    Returns None if the penetration is not positive.
    """
    s = bar_shape(x, d, A)
    pen = (x["c"] - zone_price) * d / A
    if s is None or pen <= 0:
        return None
    ratio = s["wick_brk"] * s["size"] / pen
    body = s["body_r"] * s["size"]
    z = (QUALITY_COEF["const"] + QUALITY_COEF["log_ratio"] * math.log(max(ratio, QUALITY_FLOOR))
         + QUALITY_COEF["log_body_atr"] * math.log(max(body, QUALITY_FLOOR)))
    return dict(ratio=ratio, body_atr=body, pen_mid=pen, score=1 / (1 + math.exp(-z)))
