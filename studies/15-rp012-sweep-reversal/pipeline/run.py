"""RP-012：EQ の刈り取りの確定から、逆向きに動きやすいか（探索期間のみ）。
計画：studies/15-rp012-sweep-reversal/plan.md（結果を見る前にコミット、97c48b2）。

事象（pipeline/events.py）：
  S   ：R6 の EQ の線を越え（足 p）、p〜p+3 に終値が線の内側に戻った足 q。向き＝越えと逆。
  ACC ：定着（p〜p+3 がすべて外で閉じた）。q＝p+3、向き＝越えた向き。
  Cs  ：手前20本の最高値・最安値で S と同じ定義（同じ q・向きの S は除く）。
  C0  ：探索期間のすべての 1h 足 × 買い・売り（S の q・向きは除く）。
成果（RP-011 と同じ）：足 q の確定の時刻 t0（＋0・15・30分）の最初の1分足の始値を起点に、h 分以内に +kA と −kA のどちらが先か。
  A＝足 q の1本前までの ATR(14)（1h）。y1：1h 足で ±1A、24本以内（RP-010 と同じ）。m_<分>：起点からの動き÷A。
出力：work/rp012/out_<sym>.csv.gz（事象と成果）、pen_<sym>.csv.gz（越えのすべて、まとめる前）
"""
import gzip
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402
from breakout.exec_ltf import ny_hour  # noqa: E402
from breakout.splits import split_of  # noqa: E402
import events as EV  # noqa: E402


def _load(name, rel):
    s = importlib.util.spec_from_file_location(name, ROOT / rel)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


R10 = _load("rp010_run", "studies/13-rp010-1h-break-bias/pipeline/run.py")
R11 = _load("rp011_run", "studies/14-rp011-short-horizon-bias/pipeline/run.py")

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
KS, HS, OFFS, MOVES = R11.KS, R11.HS, R11.OFFS, R11.MOVES
HZ = 24
CHUNK = 20000
WORK = ROOT / "work/rp012"


def outcomes(m, t1h, A, q, dd, y1):
    """足 q・向き dd の一覧について、Z の格子・y1・動きを返す（dict of arrays）。"""
    n = len(q)
    t0 = t1h[q] + 3600.0
    a = A[q]
    out = {"y1": np.where(dd == 1, y1[1][q], y1[-1][q])}
    for off in OFFS:
        s0 = t0 + off * 60
        i0 = np.searchsorted(m["t"], s0)
        ic = np.minimum(i0, len(m["t"]) - 1)
        good = (i0 < len(m["t"])) & (m["t"][ic] - s0 < 300)
        p0 = np.where(good, m["o"][ic], np.nan)
        out[f"ok_{off}"] = good.astype(int)
        for k in KS:
            res = {h: np.full(n, np.nan) for h in HS}
            for dirv in (1, -1):
                sel_all = np.nonzero(good & (dd == dirv))[0]
                for c in range(0, len(sel_all), CHUNK):
                    sel = sel_all[c:c + CHUNK]
                    tu, tdn = R11.first_times(m, s0[sel], i0[sel], p0[sel], a[sel], dirv, k)
                    for h in HS:
                        z = np.full(len(sel), np.nan)
                        z[(tu < tdn) & (tu < h)] = 1.0
                        z[(tdn < tu) & (tdn < h)] = 0.0
                        res[h][sel] = z
            for h in HS:
                out[f"z_{k}_{h}_{off}"] = res[h]
        if off == 0:
            for mm in MOVES:
                ie = np.searchsorted(m["t"], s0 + mm * 60) - 1
                okk = good & (ie >= i0)
                out[f"m_{mm}"] = np.where(okk, (m["c"][np.maximum(ie, 0)] - p0) * dd / a, np.nan)
    return out


def run_symbol(sym):
    bars = load_bars(h1_path(sym))
    t = np.array([b["t"] for b in bars], float)
    H, L, C = (np.array([b[k] for b in bars], float) for k in "hlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]
    y1 = {d: R10.first_hit(H, L, C, A, d, 1, 1) for d in (1, -1)}
    m = load_ltf_columns(sym, "1m")
    tmin = m["t"][0] + 86400 * 5
    expl = np.array([split_of(bars, b, HZ + 1) == "explore" if 21 <= b < len(C) - HZ - 1 else False
                     for b in range(len(C))])
    usable = expl & (t + 3600 >= tmin) & (A > 0)

    eq = EV.eq_events(bars)
    eq = eq[usable[eq.q.values]].copy()
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / f"pen_{sym}.csv.gz", "wt") as fh:          # 越えのすべて（まとめる前。結末の割合に使う）
        eq.assign(sym=sym).to_csv(fh, index=False, float_format="%.6g")
    eq["dir"] = np.where(eq.kind == "accept", eq.side, -eq.side)
    eq["set"] = np.where(eq.kind == "accept", "ACC", "S")
    eq["n_lines"] = eq.groupby(["set", "q", "dir"]).p.transform("size")
    eq = eq.sort_values(["set", "q", "dir", "depth"], ascending=[True, True, True, False]).drop_duplicates(["set", "q", "dir"])
    s_keys = set(zip(eq.loc[eq.set == "S", "q"], eq.loc[eq.set == "S", "dir"]))

    sw = EV.swing_events(bars)
    sw = sw[(sw.kind != "accept") & usable[sw.q.values]].copy()
    sw["dir"] = -sw.side
    sw = sw.sort_values(["q", "dir", "depth"], ascending=[True, True, False]).drop_duplicates(["q", "dir"])
    sw = sw[[(q, d) not in s_keys for q, d in zip(sw.q, sw.dir)]]
    sw["set"] = "Cs"

    bs = np.nonzero(usable)[0]
    c0 = pd.DataFrame(dict(q=np.r_[bs, bs], dir=np.r_[np.ones(len(bs), int), -np.ones(len(bs), int)]))
    c0 = c0[[(q, d) not in s_keys for q, d in zip(c0.q, c0.dir)]]
    c0["set"] = "C0"

    cols = ["set", "q", "dir", "kind", "p", "side", "depth", "back", "pokes", "span", "r6brk", "n_lines"]
    df = pd.concat([eq, sw, c0], ignore_index=True)
    for c in cols:
        if c not in df:
            df[c] = np.nan
    df = df[cols].reset_index(drop=True)
    df["q"] = df.q.astype(int)
    df["dir"] = df.dir.astype(int)
    df.insert(0, "sym", sym)
    df["t"] = t[df.q.values].astype(int)
    df["utc_close"] = ((df.t + 3600) // 3600 % 24).astype(int)
    df["nyblk"] = [int(12 <= ny_hour(x + 3600) < 17) for x in df.t]
    df["A"] = A[df.q.values]
    o = outcomes(m, t, A, df.q.values, df.dir.values, y1)
    df = pd.concat([df, pd.DataFrame(o)], axis=1)
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / f"out_{sym}.csv.gz", "wt") as fh:
        df.to_csv(fh, index=False, float_format="%.5g")
    print(sym, df.set.value_counts().to_dict(), flush=True)


if __name__ == "__main__":
    for s in (sys.argv[1:] or SYMS):
        run_symbol(s)
