"""Price data loading and ATR.

Price files are column-oriented JSON: `bars.t` holds UNIX seconds and `bars.o/h/l/c/v`
the prices and volume. Where each file comes from and how to download it is in
data/README.md (the files themselves are not redistributed).
"""
from __future__ import annotations

import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

# One bar: dict(t=UNIX seconds, o, h, l, c, v).
Bar = dict[str, Any]

ROOT = Path(__file__).resolve().parents[2]
XAUUSD_DUKASCOPY = ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json"
# Data provider per symbol (data/ohlcv-<timeframe>-<provider>/). Unlisted symbols use Dukascopy.
# A symbol never mixes providers.
DATA_SRC = {"SPXUSD": "histdata"}   # S&P 500: Dukascopy downloads were refused, so HistData (2026-11-25)


def data_src(sym: str) -> str:
    """Provider directory suffix for a symbol."""
    return DATA_SRC.get(sym, "dukascopy")


def h1_path(sym: str) -> Path:
    """Path of a symbol's 1-hour bar file."""
    return ROOT / f"data/ohlcv-1h-{data_src(sym)}/{sym}.json"


def load_bars(path: str | Path = XAUUSD_DUKASCOPY) -> list[Bar]:
    """Load bars as a list of dict(t, o, h, l, c, v)."""
    b = json.loads(Path(path).read_text())["bars"]
    return [dict(t=b["t"][i], o=b["o"][i], h=b["h"][i], l=b["l"][i], c=b["c"][i], v=b["v"][i])
            for i in range(len(b["t"]))]


def atr_series(bars: Sequence[Bar], n: int = 14) -> list[float | None]:
    """ATR(n) as a simple mean of true ranges.

    The value at bar i uses only data up to bar i (no look-ahead). The first n bars are None.
    """
    out: list[float | None] = [None] * len(bars)
    trs: list[float] = []
    for i in range(1, len(bars)):
        p, b = bars[i - 1], bars[i]
        trs.append(max(b["h"] - b["l"], abs(b["h"] - p["c"]), abs(b["l"] - p["c"])))
        if len(trs) >= n:
            out[i] = sum(trs[-n:]) / n
    return out


def load_ltf_columns(sym: str, tf: str = "1m") -> dict[str, np.ndarray]:
    """Load lower-timeframe bars (data/ohlcv-<tf>-<provider>/) as time-sorted arrays t, o, h, l, c.

    Joins `<symbol>.json.gz` (2025 onward) with the files split by download period,
    `<symbol>_<period>.json.gz` (e.g. 2015-2024). Where two files hold a bar with the
    same timestamp, the newer download (`<symbol>.json.gz`) wins.
    """
    import gzip

    d = ROOT / f"data/ohlcv-{tf}-{data_src(sym)}"
    parts = sorted(d.glob(f"{sym}_*.json.gz")) + [d / f"{sym}.json.gz"]
    cols: dict[str, list[np.ndarray]] = {k: [] for k in "tohlc"}
    for p in parts:
        if not p.exists():
            continue
        b = json.load(gzip.open(p))["bars"]
        for k in "tohlc":
            cols[k].append(np.asarray(b[k], float))
    out = {k: np.concatenate(v) for k, v in cols.items()}
    t = out["t"]
    idx = np.argsort(t, kind="stable")
    keep = np.ones(len(t), bool)
    ts = t[idx]
    keep[:-1] = ts[1:] != ts[:-1]                      # duplicate timestamps: keep the later-read (newer) file
    idx = idx[keep]
    return {k: v[idx] for k, v in out.items()}


def resample_htf(bars: Sequence[Bar], hours: int = 4) -> list[Bar]:
    """Aggregate 1-hour bars into `hours`-hour bars counted from 17:00 New York time.

    This matches TradingView's OANDA 4h bars (daylight saving follows the New York clock).
    A bar's time is that of its first 1-hour bar; open = first, high/low = max/min,
    close = last, volume = sum. Added 2026-11-25 for the 4h + 5m trial.
    """
    import datetime as _dt
    from zoneinfo import ZoneInfo

    ny = ZoneInfo("America/New_York")
    out: list[Bar] = []
    key0: tuple[Any, int] | None = None
    for b in bars:
        loc = _dt.datetime.fromtimestamp(b["t"], ny).replace(tzinfo=None) - _dt.timedelta(hours=17)
        key = (loc.date(), loc.hour // hours)
        if out and key == key0:
            o = out[-1]
            o["h"] = max(o["h"], b["h"]); o["l"] = min(o["l"], b["l"]); o["c"] = b["c"]; o["v"] = o.get("v", 0) + b.get("v", 0)
        else:
            out.append(dict(t=b["t"], o=b["o"], h=b["h"], l=b["l"], c=b["c"], v=b.get("v", 0)))
            key0 = key
    return out
