"""RP-014：RP-013 の量に、EQ の規模 D・形成の長さ T_f・実体÷値幅・rel＝u_H÷D・強い足の印を足す（探索期間のみ）。
計画：studies/17-rp014-relative-overshoot/plan.md（結果を見る前にコミット、b9f074e）。
入力：work/rp013/features.csv.gz（RP-013 の run.py）。出力：work/rp014/features.csv.gz
"""
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars  # noqa: E402

BODY_MIN, RATIO_MIN = 0.9354, 0.5     # 強い足（計画 §2）
WORK = ROOT / "work/rp014"


def main():
    F = pd.read_csv(gzip.open(ROOT / "work/rp013/features.csv.gz"))
    extra = []
    for sym, g in F.groupby("sym", sort=False):
        bars = load_bars(h1_path(sym))
        O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
        A = np.full(len(C), np.nan)
        A[1:] = RB._atr(H, L, C)[:-1]
        ev = {(e["b"], 1 if e["dir"] == "long" else -1): e for e in RB.detect(bars)[0]}
        for i, b, d in zip(g.index, g.b.values, g.dir.values):
            e = ev[(b, d)]
            lo = L if d == 1 else -H
            ell = d * e["L"]
            D = (ell - lo[e["s1"]:e["s2"] + 1].min()) / A[b]
            rng_b = H[b] - L[b]
            extra.append(dict(idx=i, D=D, T_f=int(b - e["s1"]), ratio=abs(C[b] - O[b]) / rng_b if rng_b > 0 else 0.0))
    X = F.join(pd.DataFrame(extra).set_index("idx"))
    X["rel"] = X.u_H / X.D
    X["strong"] = ((X.x_body >= BODY_MIN) & (X.ratio >= RATIO_MIN)).astype(int)
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / "features.csv.gz", "wt") as fh:
        X.to_csv(fh, index=False, float_format="%.5g")
    s = X[X.strong == 1]
    print("T", len(X), "強い足", len(s), "Z が決まる", int(s["z_0.7_120_0"].notna().sum()),
          "rel の3分位の境目（強い足）", np.round(np.quantile(s.rel, [1 / 3, 2 / 3]), 3))


if __name__ == "__main__":
    main()
