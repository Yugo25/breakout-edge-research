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
