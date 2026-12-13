"""RP-013：R6 の 1h の確定ブレイクについて、確定の時点で線の外の注文がどれだけ残っているかの量を出す（探索期間のみ）。
計画：studies/16-rp013-remaining-fuel/plan.md（結果を見る前にコミット、c2f2275）。

事象は RP-011 の work/rp011/z_<sym>.csv.gz の r6==1 の行（足 b × 向き dir）。成果 Z もそこから結びつける。
量（買いで書く。売りは上下を反転。A＝足 b の1本前の ATR(14)）：
  u_H ＝(H_b − ℓ)/A        ブレイク足の高値が線を越えた幅（主）
  u_C ＝(C_b − ℓ)/A        終値が線を越えた幅
  b1  ＝(H_b − W)/A        W＝2つのスイングの足の高値の大きい方
  r25・r50 ＝max(0, 1 − u_H/w)、w＝0.25・0.5
  b3  ＝(N − H_b)/A        N＝線の上で一番近い、まだ越えられていない 1h の山（なければ空）
  m_b ＝足 b の中で、高値が初めて ℓ を超えた1分足の始まりから確定までの分数（始値がすでに ℓ より上なら 60）
  neg ＝確定から120分以内に、1分足の安値がブレイク足の安値以下になった（1・0）
出力：work/rp013/features.csv.gz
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
WORK = ROOT / "work/rp013"
PIV_K = 2          # B3 の山：左右の本数
PIV_BACK = 160     # B3 の山を探す本数（R6 のスイングを覚えておく本数と同じ）
NEG_MIN = 120


def next_pool(h, b, W, a):
    """買いの形の高値 h で、足 b の前にある、W＋0.05a より上で、まだ越えられていない山のうち一番低いもの（なければ nan）。"""
    best = np.nan
    lo = max(PIV_K, b - PIV_BACK)
    for p in range(lo, b - PIV_K):                 # 山の足 p は b−3 以前（右の2本が b−1 までにそろう）
        hp = h[p]
        if hp <= W + 0.05 * a:
            continue
        if any(h[p - j] > hp or h[p + j] > hp for j in range(1, PIV_K + 1)):
            continue
        if p + 1 < b and h[p + 1:b].max() >= hp:
            continue
        if np.isnan(best) or hp < best:
            best = hp
    return best


def run_symbol(sym):
    z = pd.read_csv(gzip.open(ROOT / f"work/rp011/z_{sym}.csv.gz"))
    T = z[z.r6 == 1].reset_index(drop=True)
    bars = load_bars(h1_path(sym))
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]
    ev, _ = RB.detect(bars)
    info = {(e["b"], 1 if e["dir"] == "long" else -1): e for e in ev}
    m = load_ltf_columns(sym, "1m")
    rows = []
    for b, d in zip(T.b.values, T.dir.values):
        e = info[(b, d)]
        a = A[b]
        lv = e["L"]
        # 買いの形にそろえる
        h, l_, c, o = (H, L, C, O) if d == 1 else (-L, -H, -C, -O)
        ell = d * lv
        W = max(h[e["s1"]], h[e["s2"]])
        u_H = (h[b] - ell) / a
        N = next_pool(h, b, W, a)
        # 1分足：足 b の中で線を越えた時刻、確定後の否定
        tb, t0 = t[b], t[b] + 3600
        i0, i1 = np.searchsorted(m["t"], tb), np.searchsorted(m["t"], t0)
        mb = np.nan
        if i1 > i0:
            mh = m["h"][i0:i1] if d == 1 else -m["l"][i0:i1]
            mo = m["o"][i0] if d == 1 else -m["o"][i0]
            if mo > ell:
                mb = 60.0
            else:
                j = np.nonzero(mh > ell)[0]
                if len(j):
                    mb = (t0 - m["t"][i0 + j[0]]) / 60.0
        j0, j1 = i1, np.searchsorted(m["t"], t0 + NEG_MIN * 60)
        neg = np.nan
        if j1 > j0 and m["t"][j0] - t0 < 300:
            ml = m["l"][j0:j1] if d == 1 else -m["h"][j0:j1]
            neg = float(ml.min() <= l_[b])
        rows.append(dict(u_H=u_H, u_C=(c[b] - ell) / a, b1=(h[b] - W) / a, w_top=(W - ell) / a,
                         r25=max(0.0, 1 - u_H / 0.25), r50=max(0.0, 1 - u_H / 0.5),
                         b3=(N - h[b]) / a if not np.isnan(N) else np.nan, m_b=mb, neg=neg,
                         range_b=(h[b] - l_[b]) / a))
    F = pd.concat([T, pd.DataFrame(rows)], axis=1)
    return F


if __name__ == "__main__":
    WORK.mkdir(parents=True, exist_ok=True)
    out = []
    for s in (sys.argv[1:] or SYMS):
        F = run_symbol(s)
        out.append(F)
        print(s, "T", len(F), "Z が決まる", int(F["z_0.7_120_0"].notna().sum()),
              "m_b 欠け", int(F.m_b.isna().sum()), "B3 山なし", int(F.b3.isna().sum()), flush=True)
    D = pd.concat(out, ignore_index=True)
    with gzip.open(WORK / "features.csv.gz", "wt") as fh:
        D.to_csv(fh, index=False, float_format="%.5g")
