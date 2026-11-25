"""実トレード記録（Notion の Trading Journal「1hブレイク手法」）の分析の共通設定。

価格は TradingView の OANDA フィード（data/ohlcv-oanda-2026-11/、1h は 2026-07-01〜、5分足は 2026-10-11〜11-06）。
"""
import gzip
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

DATA = ROOT / "data/ohlcv-oanda-2026-11"
TRADES = ROOT / "data/trades-journal-2026-11.csv"
RESULTS = ROOT / "studies/05-trade-journal/results"
RESULTS.mkdir(parents=True, exist_ok=True)

SL_EXTRA_ATR = 0.05      # SL をブレイク足の外側に置く余裕（ATR倍）。RP-004 と同じ
CONFIRM_MAX_5M = 12 * 12  # 5分足の確認を待つ上限（12時間）
HORIZON_5M = 24 * 12     # 決着を見る長さ（24時間。RP-004 の24本と同じ）
SYMBOLS = ["AUDJPY", "AUDUSD", "BTCUSD", "EURAUD", "EURJPY", "EURUSD", "GBPAUD", "GBPJPY", "GBPUSD",
           "JP225USD", "NAS100USD", "NZDUSD", "SPX500USD", "US30USD", "USDCHF", "USDJPY", "XAUUSD"]


def load(sym, interval):
    """足の一覧。各要素は dict(t, o, h, l, c, v)。"""
    b = json.loads(gzip.open(DATA / f"{sym}_{interval}.json.gz").read())["bars"]
    return [dict(t=t, o=o, h=h, l=l, c=c, v=v) for t, o, h, l, c, v in zip(b["t"], b["o"], b["h"], b["l"], b["c"], b["v"])]


def shape(x, d, A):
    """ブレイク足の形。wick_dir は進行方向の髭が足の値幅に占める割合。"""
    rng = x["h"] - x["l"]
    if rng <= 0:
        return None
    up, lo = x["h"] - max(x["o"], x["c"]), min(x["o"], x["c"]) - x["l"]
    return dict(size_atr=rng / A, body_atr=abs(x["c"] - x["o"]) / A, body_ratio=abs(x["c"] - x["o"]) / rng,
                wick_dir=(up if d == 1 else lo) / rng, wick_opp=(lo if d == 1 else up) / rng,
                with_dir=int((x["c"] - x["o"]) * d > 0))


def first_5m(m5, t):
    """時刻 t 以降で最初の5分足の位置。"""
    lo, hi = 0, len(m5)
    while lo < hi:
        mid = (lo + hi) // 2
        if m5[mid]["t"] < t:
            lo = mid + 1
        else:
            hi = mid
    return lo


def resolve(m5, k, d, entry, sl, tp, horizon=HORIZON_5M):
    """5分足 k 本目以降で、SL と TP のどちらに先に触れるか。同じ足で両方なら SL（保守的）。

    返り値: +1（TP）、-1（SL）、None（horizon 内、またはデータの終わりまでに決着しない）。
    """
    for x in m5[k:k + horizon]:
        if (x["l"] <= sl) if d == 1 else (x["h"] >= sl):
            return -1
        if (x["h"] >= tp) if d == 1 else (x["l"] <= tp):
            return 1
    return None


def entries_5m(bar, d, A, m5, k0):
    """1本のブレイク足について、3つの入り方の成果（R単位、TP=1R）。

    base   : ブレイク足の終値で入る。SL はブレイク足の反対側 ± 0.05ATR。
    confirm: ブレイク足の極値（買いなら高値）を5分足の終値で越えた最初の足の終値で入る。SL は同じ。
             SL の位置に先に触れたら見送り。12時間待って出なければ見送り。
    limit  : confirm が出たあと、ブレイク足の終値まで戻ったら（指値）入る。TP・SL は base と同じ。
             戻る前に base の TP に触れたら見送り。
    """
    ext, opp = (bar["h"], bar["l"]) if d == 1 else (bar["l"], bar["h"])
    sl = opp - d * SL_EXTRA_ATR * A
    e0 = bar["c"]
    R0 = (e0 - sl) * d
    tp0 = e0 + d * R0
    out = dict(base=resolve(m5, k0, d, e0, sl, tp0), risk_atr=R0 / A, confirm=None, conf_wait_min=None,
               conf_extra_atr=None, limit=None, triggered=0)
    trig = None
    for k in range(k0, min(k0 + CONFIRM_MAX_5M, len(m5))):
        x = m5[k]
        if (x["l"] <= sl) if d == 1 else (x["h"] >= sl):
            break
        if (x["c"] - ext) * d > 0:
            trig = k
            break
    if trig is None:
        return out
    x = m5[trig]
    e1 = x["c"]
    R1 = (e1 - sl) * d
    out.update(triggered=1, conf_wait_min=(trig - k0 + 1) * 5, conf_extra_atr=(e1 - e0) * d / A,
               confirm=resolve(m5, trig + 1, d, e1, sl, e1 + d * R1))
    # 指値：確認のあと、e0 に戻るか（base の TP より先に）
    for k in range(trig + 1, min(trig + 1 + HORIZON_5M, len(m5))):
        y = m5[k]
        if (y["h"] >= tp0) if d == 1 else (y["l"] <= tp0):
            out["limit"] = 0          # 戻らずに TP 水準へ：取り逃し（0R）
            break
        if (y["l"] <= e0) if d == 1 else (y["h"] >= e0):
            # 同じ足で SL まで行っていれば負け
            if (y["l"] <= sl) if d == 1 else (y["h"] >= sl):
                out["limit"] = -1
            else:
                out["limit"] = resolve(m5, k + 1, d, e0, sl, tp0)
            break
    return out
