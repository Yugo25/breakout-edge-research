"""RP-015：R6 の確定ブレイクで、確定直後に入る取引（E1〜E3）の結果を、スプレッド込みと払う前で出す（探索期間のみ）。
計画：studies/18-rp015-close-entry-trades/plan.md（結果を見る前にコミット、c1d3759）。

入力：work/rp014/features.csv.gz（事象・強い足・rel）。出力：work/rp015/trades.csv.gz
データは bid。買いは ask（bid＋s）で入り bid で出る。売りは bid で入り ask（bid＋s）で出る。
同じ1分足で SL と TP の両方に届いたら SL が先。決着しなければ時間切れの1分足の終値で出る。
"""
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402

SPREAD = {"XAUUSD": 0.35, "EURUSD": 0.00008, "SPXUSD": 0.5}   # 規則書 §2
WORK = ROOT / "work/rp015"


def simulate(m, i0, t0, d, E, sl_dist, tp_dist, s, minutes):
    """入値 E（買いは ask、売りは bid）から、SL・TP の距離（価格）で。返り値 (損益〔価格〕, 結末 'tp'/'sl'/'time')。"""
    i1 = np.searchsorted(m["t"], t0 + minutes * 60)
    h, l_, c = m["h"][i0:i1], m["l"][i0:i1], m["c"][i0:i1]
    if d == 1:
        sl_hit = l_ <= E - sl_dist                 # bid
        tp_hit = h >= E + tp_dist
    else:
        sl_hit = h + s >= E + sl_dist              # ask
        tp_hit = l_ + s <= E - tp_dist
    js = np.nonzero(sl_hit)[0]
    jt = np.nonzero(tp_hit)[0]
    fs = js[0] if len(js) else 10**9
    ft = jt[0] if len(jt) else 10**9
    if fs == 10**9 and ft == 10**9:
        last = c[-1]
        pnl = (last - E) if d == 1 else (E - (last + s))
        return pnl, "time"
    if fs <= ft:
        return -sl_dist, "sl"
    return tp_dist, "tp"


def main():
    F = pd.read_csv(gzip.open(ROOT / "work/rp014/features.csv.gz"))
    rows = []
    for sym, g in F.groupby("sym", sort=False):
        bars = load_bars(h1_path(sym))
        t = np.array([x["t"] for x in bars], float)
        H, L, C = (np.array([x[k] for x in bars], float) for k in "hlc")
        A = np.full(len(C), np.nan)
        A[1:] = RB._atr(H, L, C)[:-1]
        m = load_ltf_columns(sym, "1m")
        sp = SPREAD[sym]
        for _, r in g.iterrows():
            b, d = int(r.b), int(r.dir)
            a, t0 = A[b], t[b] + 3600
            i0 = np.searchsorted(m["t"], t0)
            if i0 >= len(m["t"]) or m["t"][i0] - t0 >= 300:
                continue
            o = m["o"][i0]
            out = dict(sym=sym, b=b, t=int(t[b]), dir=d, strong=int(r.strong), rel=r.rel, A=a, spread_A=sp / a)
            for tag, s in (("net", sp), ("gross", 0.0)):
                E = o + s if d == 1 else o
                # E1：±0.7A、120分。E3：同じで60分
                for name, mins in (("e1", 120), ("e3", 60)):
                    pnl, how = simulate(m, i0, t0, d, E, 0.7 * a, 0.7 * a, s, mins)
                    out[f"{name}_{tag}"] = pnl / (0.7 * a)
                    out[f"{name}_{tag}_how"] = how
                # E2：SL＝ブレイク足の反対側から 0.05A 外（最小 0.2A）、TP＝1.5倍、120分
                if d == 1:
                    dist = E - (L[b] - 0.05 * a)
                else:
                    dist = (H[b] + 0.05 * a) - E
                dist = max(dist, 0.2 * a)
                pnl, how = simulate(m, i0, t0, d, E, dist, 1.5 * dist, s, 120)
                out[f"e2_{tag}"] = pnl / dist
                out[f"e2_{tag}_how"] = how
                if tag == "net":
                    out["e2_sl_A"] = dist / a
            rows.append(out)
        print(sym, "取引", sum(1 for x in rows if x["sym"] == sym), flush=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / "trades.csv.gz", "wt") as fh:
        pd.DataFrame(rows).to_csv(fh, index=False, float_format="%.5g")


if __name__ == "__main__":
    main()
