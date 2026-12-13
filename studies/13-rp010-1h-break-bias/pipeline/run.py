"""RP-010：1h の EQ（R6）の確定ブレイクのあとの値動きを、ブレイクのない 1h 足と比べる（1h 足だけ。執行は通さない）。
計画：studies/13-rp010-1h-break-bias/plan.md（結果を見る前にコミット、809e7e4）。

探索期間のすべての 1h 足 b × 向き d（買い +1・売り −1）について、印と成果を出す。
  r6    ：その足・その向きで R6 v1.1 の確定ブレイク（eqrebound.detect）が起きた（T）
  v17   ：その足・その向きで v1.7 の確定ブレイク（eqlevel.detect）が起きた（副）
  x_body：向きをそろえた実体 d·(C_b − O_b)/A
  prev_up：d·(C_b − C_{b−1}) > 0（C2 の条件）
  don20 ：終値が手前20本の最高値（売りは最安値）を越えた（C3 の条件）
  nyblk ：確定（足 b の終わり）が NY 12〜17時（いまの手法では見送る時間帯）
  y1    ：+1A と −1A のどちらが先か（1・0。同じ足で両方／24本以内に届かない は空）
  y2    ：+2A と −1A のどちらが先か（同上）
  r24   ：d·(C_{b+24} − C_b)/A
A＝足 b の1本前の ATR(14)（eqrebound._atr。R6 の事象の atr と同じ）。
区分：既定は探索期間（split_of が "explore" の足だけ）。--split confirm は確認期間（事前登録 `protocol.md` をコミットしたあと1回だけ）。
確認期間からは XAUUSD 2023-01〜03 を除く（本人の決定 2026-11-27：規則づくりに使ったため。ブレイク足の始まりで判定）。
保留期間・前向き期間の成果は計算しない。
使い方: python3 studies/13-rp010-1h-break-bias/pipeline/run.py [--sym XAUUSD ...] [--split confirm]
出力: work/rp010/bars_<sym>.csv.gz（探索）・bars_<sym>_confirm.csv.gz（確認）
"""
import argparse
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqlevel as E  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars  # noqa: E402
from breakout.exec_ltf import ny_hour  # noqa: E402
from breakout.splits import split_of  # noqa: E402

HZ = 24
SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
WORK = ROOT / "work/rp010"
USED_FOR_RULES = {"XAUUSD": (1672531200, 1680307200)}   # 2023-01-01〜2023-04-01（UTC）。確認期間から外す（2026-11-27 本人の決定）


def first_hit(H, L, C, A, d, up_k, dn_k, hz=HZ):
    """各足 b について、終値から d の向きに +up_k·A と逆に −dn_k·A のどちらに先に届くか（b+1〜b+hz の高値・安値）。
    返り値：1.0（上が先）・0.0（下が先）・nan（同じ足で両方、または届かない）。最後の hz 本は nan。"""
    n = len(C)
    out = np.full(n, np.nan)
    m = n - hz
    if m <= 0:
        return out
    idx = np.arange(m)[:, None] + np.arange(1, hz + 1)[None, :]
    c, a = C[:m, None], A[:m, None]
    if d == 1:
        up, dn = H[idx] >= c + up_k * a, L[idx] <= c - dn_k * a
    else:
        up, dn = L[idx] <= c - up_k * a, H[idx] >= c + dn_k * a
    BIG = hz + 5
    fu = np.where(up.any(1), up.argmax(1), BIG)
    fd = np.where(dn.any(1), dn.argmax(1), BIG)
    res = np.full(m, np.nan)
    res[fu < fd] = 1.0
    res[fd < fu] = 0.0                                  # 同じ足（fu == fd < BIG）と、どちらも届かない（BIG）は nan
    out[:m] = res
    return out


def run_symbol(sym, split="explore"):
    bars = load_bars(h1_path(sym))
    t = np.array([b["t"] for b in bars], float)
    O, H, L, C = (np.array([b[k] for b in bars], float) for k in "ohlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]                      # 足 b の値＝ b−1 までの ATR
    r6, _ = RB.detect(bars)
    v17, _ = E.detect(bars)
    s_r6 = {(e["b"], 1 if e["dir"] == "long" else -1) for e in r6}
    s_v17 = {(e["b"], 1 if e["dir"] == "long" else -1) for e in v17}
    ok = np.zeros(len(C), bool)
    for b in range(21, len(C) - HZ - 1):
        ok[b] = split_of(bars, b, HZ + 1) == split and A[b] > 0
        if split == "confirm" and sym in USED_FOR_RULES and USED_FOR_RULES[sym][0] <= t[b] < USED_FOR_RULES[sym][1]:
            ok[b] = False
    hi20 = pd.Series(H).shift(1).rolling(20).max().values
    lo20 = pd.Series(L).shift(1).rolling(20).min().values
    nyblk = np.array([12 <= ny_hour(x + 3600) < 17 for x in t])
    frames = []
    for d in (1, -1):
        y1 = first_hit(H, L, C, A, d, 1, 1)
        y2 = first_hit(H, L, C, A, d, 2, 1)
        r24 = np.full(len(C), np.nan)
        r24[:-HZ] = d * (C[HZ:] - C[:-HZ]) / A[:-HZ]
        prev = np.r_[np.nan, C[:-1]]
        bs = np.nonzero(ok)[0]
        frames.append(pd.DataFrame(dict(
            sym=sym, b=bs, t=t[bs].astype(int), dir=d,
            r6=[int((b, d) in s_r6) for b in bs], v17=[int((b, d) in s_v17) for b in bs],
            x_body=np.round(d * (C[bs] - O[bs]) / A[bs], 4), prev_up=(d * (C[bs] - prev[bs]) > 0).astype(int),
            don20=((C[bs] > hi20[bs]) if d == 1 else (C[bs] < lo20[bs])).astype(int), nyblk=nyblk[bs].astype(int),
            y1=y1[bs], y2=y2[bs], r24=np.round(r24[bs], 4))))
    df = pd.concat(frames, ignore_index=True)
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / f"bars_{sym}{'' if split == 'explore' else '_' + split}.csv.gz", "wt") as fh:
        df.to_csv(fh, index=False)
    print(sym, split, "足×向き", len(df), "R6", int(df.r6.sum()), "v1.7", int(df.v17.sum()), flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sym", nargs="*", default=SYMS)
    ap.add_argument("--split", default="explore", choices=["explore", "confirm"])
    a = ap.parse_args()
    for s in a.sym:
        run_symbol(s, a.split)


if __name__ == "__main__":
    main()
