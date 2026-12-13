"""Matched random bars, the comparison baseline (docs/algorithms/validation-methods.md §3).

For each event, K bars are drawn at random from the same period among bars that have
  - the same year, the same UTC hour and the same direction, and
  - a risk size (R / ATR) within +/- RISK_TOL of the event's.
Each drawn bar is treated as if it were the break bar, and its outcome is computed
with the same trading rules as the event.
"""
from __future__ import annotations

import datetime as dt
import random
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from .outcomes import trade_for
from .splits import split_of

Bar = dict[str, Any]
PoolKey = tuple[int, int, int]          # (year, UTC hour, direction)

K = 5
RISK_TOL = 0.20


def risk_atr(x: Bar, d: int, A: float, spread: float, sl_extra_atr: float) -> float:
    """Risk size (R / ATR) if bar x were the break bar; same definition as outcomes.trade_for."""
    if d == 1:
        return ((x["c"] + spread) - (x["l"] - spread - sl_extra_atr * A)) / A
    return ((x["h"] + spread + sl_extra_atr * A) - x["c"]) / A


def build_pool(bars: Sequence[Bar], atr: Sequence[float | None], split: str, horizon: int,
               spread: float, sl_extra_atr: float) -> dict[PoolKey, list[tuple[int, float]]]:
    """(year, UTC hour, direction) -> [(bar index, risk size)], for bars in period `split` only."""
    pool: dict[PoolKey, list[tuple[int, float]]] = defaultdict(list)
    for i in range(15, len(bars) - horizon):
        A = atr[i - 1]
        if not A or split_of(bars, i, horizon) != split:
            continue
        t = dt.datetime.fromtimestamp(bars[i]["t"], dt.timezone.utc)
        for d in (1, -1):
            pool[(t.year, t.hour, d)].append((i, risk_atr(bars[i], d, A, spread, sl_extra_atr)))
    return pool


def matched_random(bars: Sequence[Bar], atr: Sequence[float | None], events: Sequence[dict[str, Any]],
                   pool: dict[PoolKey, list[tuple[int, float]]], spread: float, sl_extra_atr: float,
                   horizon: int, seed: int, k: int = K,
                   tol: float = RISK_TOL) -> tuple[list[dict[str, Any]], int]:
    """Outcomes of the matched random bars for every event, and the number of events with fewer than k candidates.

    Each event must contain b, dir ("long" / "short") and risk_atr.
    """
    rnd = random.Random(seed)
    rows: list[dict[str, Any]] = []
    short = 0
    for e in events:
        b, d = int(e["b"]), (1 if e["dir"] == "long" else -1)
        t = dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc)
        r0 = float(e["risk_atr"])
        cand = [i for i, r in pool[(t.year, t.hour, d)] if i != b and abs(r - r0) <= tol * r0]
        if len(cand) < k:
            short += 1
        for i in rnd.sample(cand, min(k, len(cand))):
            A = atr[i - 1]
            assert A is not None                 # pool only holds bars with a defined ATR
            o = trade_for(bars, i, d, A, spread, sl_extra_atr, horizon)
            assert o is not None                 # risk is positive by construction (spread and buffer > 0)
            rows.append(dict(event_b=b, rand_b=i, **o))
    return rows, short
