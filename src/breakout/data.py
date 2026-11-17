"""価格データの読み込みと ATR。

データは列形式の JSON（`bars.t` が UNIX秒、`bars.o/h/l/c/v`）。提供元と取得方法は data/README.md。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
XAUUSD_DUKASCOPY = ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json"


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
    """Dukascopy の下位足（data/ohlcv-<tf>-dukascopy/）を、時刻順の配列 dict(t, o, h, l, c) で返す。
    `<銘柄>.json.gz`（2025年以降）と、取得の時期で分けた `<銘柄>_<期間>.json.gz`（2015〜2024 など）をつなげる。
    同じ時刻の足が重なれば、新しく取得したファイル（`<銘柄>.json.gz`）を残す。"""
    import gzip
    import numpy as np
    d = ROOT / f"data/ohlcv-{tf}-dukascopy"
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
