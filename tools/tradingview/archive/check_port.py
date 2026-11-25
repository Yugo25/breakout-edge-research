"""aoi_break_v7.pine の処理の順序（足ごとの反応の更新・前処理・選択）を Python で書き写し、
src/breakout/aoi.py の detect_events と同じ事象になるかを確かめる。Pine の文法の検査ではない。

使い方: python3 tools/tradingview/archive/check_port.py [銘柄 ...]   （data/ohlcv-oanda-2026-11/ の1h足）
"""
import statistics as st
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/05-trade-journal/pipeline"))
from common import load  # noqa: E402

from breakout.aoi import PARAMS_V7 as P, detect_events  # noqa: E402
from breakout.data import atr_series  # noqa: E402

K, TH, RL, W, OV, EXT, BT, FMIN, FMAX, LB, MR = (P[k] for k in ("k", "theta", "react_look", "w", "overshoot", "ext", "body_tol",
                                                               "form_min", "form_max", "lookback", "min_react"))
BRK, BRKP = P["brk"], P["brk_price"]


def pine(bars):
    atr = atr_series(bars, 14)
    pend, rx, events = [], [], []
    for bi, x in enumerate(bars):
        # 1. 反応の更新
        keep = []
        for (pb, pp, pbody, pk, pa) in pend:
            if bi - pb > RL:
                continue
            if pk == 1:
                if x["h"] > pp:
                    continue
                if x["l"] <= pp - TH * pa:
                    rx.append((bi, pb, pp, pbody, 1)); continue
            else:
                if x["l"] < pp:
                    continue
                if x["h"] >= pp + TH * pa:
                    rx.append((bi, pb, pp, pbody, -1)); continue
            keep.append((pb, pp, pbody, pk, pa))
        pend = keep
        if bi >= K and atr[bi] is not None:
            if x["h"] > max(bars[j]["h"] for j in range(bi - K, bi)):
                pend.append((bi, x["h"], max(x["o"], x["c"]), 1, atr[bi]))
            if x["l"] < min(bars[j]["l"] for j in range(bi - K, bi)):
                pend.append((bi, x["l"], min(x["o"], x["c"]), -1, atr[bi]))
        rx = [r for r in rx if r[1] >= bi - LB - 2]
        # 2. ブレイク
        if bi <= LB or atr[bi - 1] is None:
            continue
        A, b = atr[bi - 1], bi
        best = None

        def cl(edge, d, price):
            ln = edge + d * BRK * A
            alt = price + d * BRKP * A
            return max(ln, alt) if d == 1 else min(ln, alt)

        def beyond(q, edge, d, price):
            y = bars[q]; kb = max(BT, BRK); ln = cl(edge, d, price)
            return (y["c"] > ln or max(y["o"], y["c"]) > edge + kb * A) if d == 1 else (y["c"] < ln or min(y["o"], y["c"]) < edge - kb * A)

        for d in (1, -1):
            c = sorted([r for r in rx if r[4] == d and r[0] <= b - 1 and r[1] >= b - LB], key=lambda r: r[2])
            m = len(c)
            if m < MR:
                continue
            for s in range(m):
                e = s
                while e + 1 < m and c[e + 1][2] - c[s][2] <= W * A:
                    e += 1
                if e - s + 1 < MR:
                    continue
                if sum(1 for i in range(s, e + 1) if c[i][1] >= b - FMAX) < MR:
                    continue
                if not (x["c"] > c[s][2] if d == 1 else x["c"] < c[e][2]):
                    continue
                tol = EXT * A
                edge0 = c[e][2] if d == 1 else c[s][2]
                price0 = st.median(c[i][2] for i in range(s, e + 1))
                lo = max(0, b - LB); reset = lo
                for q in range(b - 1, lo - 1, -1):
                    if beyond(q, edge0, d, price0):
                        reset = q + 1; break
                grp = [c[i] for i in range(s, e + 1) if c[i][1] >= reset]
                if len(grp) < MR:
                    continue
                top, bot = max(r[2] for r in grp), min(r[2] for r in grp)
                oth = [c[i] for i in range(m) if (i < s or i > e) and c[i][1] >= reset]
                if d == 1:
                    ext = [r for r in oth if top < r[2] <= top + OV * A and r[3] <= top + tol]
                else:
                    ext = [r for r in oth if bot - OV * A <= r[2] < bot and r[3] >= bot - tol]
                rs = grp + ext
                first = min(r[1] for r in rs)
                price = st.median(r[2] for r in rs)
                if not FMIN <= b - first <= FMAX:
                    continue
                bad = False
                for r in oth:
                    if r[1] < b - FMAX and ((d == 1 and top - W * A <= r[2] <= top + OV * A and r[3] <= top + tol) or
                                            (d == -1 and bot - OV * A <= r[2] <= bot + W * A and r[3] >= bot - tol)):
                        bad = True; break
                if bad:
                    continue
                edge = top if d == 1 else bot
                bl = cl(edge, d, price)
                if not (x["c"] > bl if d == 1 else x["c"] < bl):
                    continue
                if any(beyond(q, edge, d, price) for q in range(first, b)):
                    continue
                key = (len(rs), -(top - bot))
                if best is None or key > best[0]:
                    best = (key, d, top, bot, len(rs), b - first)
        if best:
            events.append((b, "long" if best[1] == 1 else "short", best[2], best[3], best[4], best[5]))
    return events


for sym in sys.argv[1:] or ["XAUUSD", "EURUSD", "USDJPY", "NAS100USD"]:
    bars = load(sym, "1h")
    ref = {(e["b"], e["dir"], e["zone_top"], e["zone_bot"], e["n_react"], e["formation"]) for e in detect_events(bars)[0] if e["b"] > LB}
    got = set(pine(bars))
    print(f"{sym}: Python {len(ref)}件、Pine の書き写し {len(got)}件、一致 {len(ref & got)}件、片方だけ {len(ref ^ got)}件")
