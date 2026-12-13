"""Time splits: exploration, confirmation, hold-out and forward periods (RP-001 §9).

The exploration periods may be used any number of times. The confirmation and
hold-out periods are opened once, and only after the study's hypothesis and test
have been committed (pre-registration). The forward period (from 2026-11-16) is
reserved for RP-006's pre-registered prospective test
(studies/08-rp006-entry-timing/plan.md §4).

An event whose outcome window (the `horizon` bars after the break bar) crosses a
period boundary is labelled "purged" and dropped, so that no outcome leaks from
one period into another.
"""
from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Any


def _ts(s: str) -> int:
    """ISO date (UTC) -> UNIX seconds."""
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())


# (name, start inclusive, end exclusive), in UNIX seconds. Gaps between periods are purged.
PERIODS: list[tuple[str, int, int]] = [
    ("explore", _ts("2015-01-01"), _ts("2023-01-01")),
    ("confirm", _ts("2023-01-01"), _ts("2025-01-01")),
    ("explore", _ts("2025-01-01"), _ts("2026-04-27")),
    ("holdout", _ts("2026-05-01"), _ts("2026-08-28")),
    ("explore", _ts("2026-09-01"), _ts("2026-11-16")),
    ("forward", _ts("2026-11-16"), _ts("2100-01-01")),   # RP-006 §4: no outcomes until its pre-registered test
]


def period_of(ts: int) -> tuple[str, int | None]:
    """Return (period name, end of that period) for a timestamp, or ("purged", None) if it falls in a gap."""
    for name, a, b in PERIODS:
        if a <= ts < b:
            return name, b
    return "purged", None


def split_of(bars: Sequence[dict[str, Any]], b: int, horizon: int) -> str:
    """Period of the break bar `b`; "purged" if bars b+1 .. b+horizon cross a period boundary."""
    name, end = period_of(bars[b]["t"])
    if name == "purged" or end is None:
        return "purged"
    last = bars[min(b + horizon, len(bars) - 1)]["t"]
    return name if last < end else "purged"
