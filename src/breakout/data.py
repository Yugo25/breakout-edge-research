"""価格データの読み込みと ATR。

データは列形式の JSON（`bars.t` が UNIX秒、`bars.o/h/l/c/v`）。提供元と取得方法は data/README.md。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
XAUUSD_DUKASCOPY = ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json"
# 銘柄ごとの提供元（data/ohlcv-<足>-<提供元>/）。書いていない銘柄は Dukascopy。1つの銘柄の中では提供元を混ぜない。
DATA_SRC = {"SPXUSD": "histdata"}   # S&P 500：Dukascopy から取れなかったため HistData（2026-11-25、data/README.md）


def data_src(sym):
    return DATA_SRC.get(sym, "dukascopy")


def h1_path(sym):
    """銘柄の 1h 足のファイル。"""
    return ROOT / f"data/ohlcv-1h-{data_src(sym)}/{sym}.json"


def load_bars(path=XAUUSD_DUKASCOPY):
    """足の一覧。各要素は dict(t, o, h, l, c, v)。"""
    b = json.loads(Path(path).read_text())["bars"]
    return [dict(t=b["t"][i], o=b["o"][i], h=b["h"][i], l=b["l"][i], c=b["c"][i], v=b["v"][i])
            for i in range(len(b["t"]))]


def atr_series(bars, n=14):
    """ATR(n)（真の値幅の単純平均）。足 i の値は、足 i までのデータだけで決まる。最初の n 本は None。"""
    out = [None] * len(bars)
    trs = []
    for i in range(1, len(bars)):
        p, b = bars[i - 1], bars[i]
        trs.append(max(b["h"] - b["l"], abs(b["h"] - p["c"]), abs(b["l"] - p["c"])))
        if len(trs) >= n:
            out[i] = sum(trs[-n:]) / n
    return out


def load_ltf_columns(sym, tf="1m"):
    """下位足（data/ohlcv-<tf>-<提供元>/。提供元は data_src）を、時刻順の配列 dict(t, o, h, l, c) で返す。
    `<銘柄>.json.gz`（2025年以降）と、取得の時期で分けた `<銘柄>_<期間>.json.gz`（2015〜2024 など）をつなげる。
    同じ時刻の足が重なれば、新しく取得したファイル（`<銘柄>.json.gz`）を残す。"""
    import gzip
    import numpy as np
    d = ROOT / f"data/ohlcv-{tf}-{data_src(sym)}"
    parts = sorted(d.glob(f"{sym}_*.json.gz")) + [d / f"{sym}.json.gz"]
    cols = {k: [] for k in "tohlc"}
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
    keep[:-1] = ts[1:] != ts[:-1]                      # 重なった時刻は、後に読んだ（新しい）ほうを残す
    idx = idx[keep]
    return {k: v[idx] for k, v in out.items()}


def resample_htf(bars, hours=4):
    """1h 足を、NY 17:00 から数えた hours 時間ごとの足にまとめる（TradingView の OANDA の 4h 足と同じ区切り。夏時間は NY の時計に従う）。
    足の時刻は、その区切りの最初の 1h 足の時刻。始値＝最初、高値・安値＝最大・最小、終値＝最後、出来高＝合計。2026-11-25（4h＋5分足の試行）。"""
    import datetime as _dt
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    out, key0 = [], None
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
