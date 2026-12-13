"""RP-011：R6 の 1h の確定ブレイクのあと1〜2時間、1分足の規模の偏り（探索期間のみ）。
計画：studies/14-rp011-short-horizon-bias/plan.md（結果を見る前にコミット、6ff8bb1）。

足×向きの一覧は RP-010 の work/rp010/bars_<sym>.csv.gz（探索期間）をそのまま使う（T・C0・C2 の印も同じ）。
起点：確定の時刻 t0（＋0・15・30分）の最初の1分足の始値。起点の1分足が予定の時刻から5分以上遅れていれば、その起点は欠ける。
Z_k_h_o：起点 o 分から h 分以内に、d の向きに +kA と −kA のどちらが先か（1・0。同じ1分足で両方・届かない は空）。
m_<分>：起点（t0）からの動き d·(終値 − 起点)÷A（その分までの最後の1分足の終値）。
出力：work/rp011/z_<sym>.csv.gz、path_<sym>.npz（5分ごとの道筋 0〜120分、t0 起点）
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

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
KS = (0.25, 0.5, 0.7, 1.0)
HS = (60, 120)
OFFS = (0, 15, 30)
MOVES = (5, 15, 30, 60, 120)
PATH_MIN = np.arange(0, 121, 5)
WIN = 125                # 1分足の窓（本）。時刻で h 分に切る
WORK = ROOT / "work/rp011"


def first_times(m, s0, idx_s, p0, A, d, k, wmax=120):
    """各起点について、+kA・−kA に最初に届いた分（起点からの経過分）。届かなければ inf。"""
    n = len(idx_s)
    I = idx_s[:, None] + np.arange(WIN)[None, :]
    I = np.minimum(I, len(m["t"]) - 1)
    tt = (m["t"][I] - s0[:, None]) / 60.0
    ok = (tt >= 0) & (tt < wmax) & (I < len(m["t"]))
    H, L = m["h"][I], m["l"][I]
    up_lvl, dn_lvl = p0 + d * k * A, p0 - d * k * A
    if d == 1:
        up, dn = (H >= up_lvl[:, None]) & ok, (L <= dn_lvl[:, None]) & ok
    else:
        up, dn = (L <= up_lvl[:, None]) & ok, (H >= dn_lvl[:, None]) & ok

    def ft(x):
        has = x.any(1)
        j = x.argmax(1)
        return np.where(has, tt[np.arange(n), j], np.inf)
    return ft(up), ft(dn)


def run_symbol(sym):
    d = pd.read_csv(gzip.open(ROOT / f"work/rp010/bars_{sym}.csv.gz"))
    bars = load_bars(h1_path(sym))
    H1, L1, C1 = (np.array([b[k] for b in bars], float) for k in "hlc")
    A = np.full(len(C1), np.nan)
    A[1:] = RB._atr(H1, L1, C1)[:-1]
    m = load_ltf_columns(sym, "1m")
    d = d[d.t + 3600 >= m["t"][0] + 86400 * 5].reset_index(drop=True)
    t0 = (d.t.values + 3600).astype(float)
    a = A[d.b.values]
    dd = d.dir.values
    out = {}
    paths = None
    for off in OFFS:
        s0 = t0 + off * 60
        i0 = np.searchsorted(m["t"], s0)
        good = (i0 < len(m["t"])) & (np.take(m["t"], np.minimum(i0, len(m["t"]) - 1)) - s0 < 300)
        p0 = np.where(good, m["o"][np.minimum(i0, len(m["t"]) - 1)], np.nan)
        out[f"ok_{off}"] = good.astype(int)
        for k in KS:
            res = {h: np.full(len(d), np.nan) for h in HS}
            tie = np.zeros(len(d), bool)
            for dirv in (1, -1):
                sel = np.nonzero(good & (dd == dirv))[0]
                tu, tdn = first_times(m, s0[sel], i0[sel], p0[sel], a[sel], dirv, k)
                for h in HS:
                    z = np.full(len(sel), np.nan)
                    z[(tu < tdn) & (tu < h)] = 1.0
                    z[(tdn < tu) & (tdn < h)] = 0.0
                    res[h][sel] = z
                    if k == 0.7 and h == 120 and off == 0:
                        tie[sel] = (tu == tdn) & (tu < h)
            for h in HS:
                out[f"z_{k}_{h}_{off}"] = res[h]
            if k == 0.7 and off == 0:
                out["tie_main"] = tie.astype(int)
        if off == 0:
            # 道筋：t0 起点の各時点までの最後の1分足の終値
            P = np.full((len(d), len(PATH_MIN)), np.nan, np.float32)
            for j, mm in enumerate(PATH_MIN):
                if mm == 0:
                    P[:, j] = 0.0
                    continue
                ie = np.searchsorted(m["t"], s0 + mm * 60) - 1          # その時刻より前の最後の1分足
                okk = good & (ie >= i0)
                val = (m["c"][np.maximum(ie, 0)] - p0) * dd / a
                P[:, j] = np.where(okk, val, np.nan)
            paths = P
            for mm in MOVES:
                out[f"m_{mm}"] = P[:, list(PATH_MIN).index(mm)]
    z = pd.concat([d[["sym", "b", "t", "dir", "r6", "x_body", "prev_up", "nyblk"]], pd.DataFrame(out)], axis=1)
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / f"z_{sym}.csv.gz", "wt") as fh:
        z.to_csv(fh, index=False, float_format="%.5g")
    np.savez_compressed(WORK / f"path_{sym}.npz", P=paths, minutes=PATH_MIN)
    print(sym, len(z), "T", int(z.r6.sum()), "起点の欠け", {o: int((z[f'ok_{o}'] == 0).sum()) for o in OFFS}, flush=True)


if __name__ == "__main__":
    for s in (sys.argv[1:] or SYMS):
        run_symbol(s)
