"""条件をそろえたランダムな足（比較の基準）。仕様は docs/algorithms/validation-methods.md §3。

各事象について、同じ区分の足のうち
  - 同じ年・同じ時刻（UTC の時）・同じ向き
  - リスク幅（R ÷ ATR）が事象の ±RISK_TOL 以内
の足をランダムに K 本選び、その足をブレイク足とみなして、同じ売買ルールで成果を計算する。
"""
import datetime as dt
import random
from collections import defaultdict

from .outcomes import trade_for
from .splits import split_of

K = 5
RISK_TOL = 0.20


def risk_atr(x, d, A, spread, sl_extra_atr):
    """足 x をブレイク足とみなしたときのリスク幅（R ÷ ATR）。outcomes.trade_for と同じ定義。"""
    if d == 1:
        return ((x["c"] + spread) - (x["l"] - spread - sl_extra_atr * A)) / A
    return ((x["h"] + spread + sl_extra_atr * A) - x["c"]) / A


def build_pool(bars, atr, split, horizon, spread, sl_extra_atr):
    """(年, UTCの時, 向き) → [(足, リスク幅)]。区分 split に入る足だけ。"""
    pool = defaultdict(list)
    for i in range(15, len(bars) - horizon):
        A = atr[i - 1]
        if not A or split_of(bars, i, horizon) != split:
            continue
        t = dt.datetime.fromtimestamp(bars[i]["t"], dt.timezone.utc)
        for d in (1, -1):
            pool[(t.year, t.hour, d)].append((i, risk_atr(bars[i], d, A, spread, sl_extra_atr)))
    return pool


def matched_random(bars, atr, events, pool, spread, sl_extra_atr, horizon, seed, k=K, tol=RISK_TOL):
    """各事象に対応するランダムな足の成果の一覧と、候補が k 本に満たなかった事象の数。

    events の各要素は dict(b, dir, risk_atr) を含むこと。
    """
    rnd = random.Random(seed)
    rows, short = [], 0
    for e in events:
        b, d = int(e["b"]), (1 if e["dir"] == "long" else -1)
        t = dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc)
        r0 = float(e["risk_atr"])
        cand = [i for i, r in pool[(t.year, t.hour, d)] if i != b and abs(r - r0) <= tol * r0]
        if len(cand) < k:
            short += 1
        for i in rnd.sample(cand, min(k, len(cand))):
            o = trade_for(bars, i, d, atr[i - 1], spread, sl_extra_atr, horizon)
            rows.append(dict(event_b=b, rand_b=i, **o))
    return rows, short
