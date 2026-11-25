"""AOI の強さの評価 第1回（32件）を写す粗い点数を作り、確定ブレイクの全事象で成果と比べる（探索期間のみ、目安）。

評価が「強い」かどうかを、独立した点の数・反発の回数・ブレイク足の大きさ・ブレイク足の逆側のヒゲ・前方の余地
（いずれも log(1+x) を標準化）のロジスティック回帰で写す。32件での当てはめなので、点数は目安にすぎない。

使い方: python3 studies/06-aoi-v8-detection/pipeline/v85_review_score.py   （diagnose_v84.py を2銘柄で実行し、round1_answers.csv がある状態で）
出力:   studies/06-aoi-v8-detection/results/v85_review/round1_score.out
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import LeaveOneOut, cross_val_predict

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402

ROOT = LT.ROOT
DIR = ROOT / "studies/06-aoi-v8-detection/results/v85_review"
FE = ["points", "rebounds", "bb_size", "room_120", "bb_wick_opp"]
SETS = (("XAUUSD", "v84_diag_events.csv", "net1_s0.35"), ("EURUSD", "v84_diag_events_eurusd.csv", "net1_s8e-05"))


def main():
    rng = np.random.default_rng(LT.SEED)
    F = pd.concat([pd.read_csv(ROOT / "work/aoi_v8" / f)[FE + ["b", "br_1_1", "date", c]].rename(columns={c: "net"}).assign(sym=s)
                   for s, f, c in SETS], ignore_index=True).dropna(subset=FE).reset_index(drop=True)
    for f in FE:
        v = np.log1p(F[f].clip(lower=0))
        F[f + "_z"] = (v - v.mean()) / v.std()
    Z = [f + "_z" for f in FE]
    A = pd.read_csv(DIR / "round1_answers.csv").merge(pd.read_csv(DIR / "round1_key.csv")[["id", "sym", "b"]], on="id").merge(F, on=["sym", "b"])
    y = (A.verdict == "ok").astype(int)
    loo = cross_val_predict(LogisticRegression(), A[Z], y, cv=LeaveOneOut(), method="predict_proba")[:, 1]
    lr = LogisticRegression().fit(A[Z], y)
    F["s"] = lr.predict_proba(F[Z])[:, 1]
    out = ["# 評価を写す粗い点数と、確定ブレイクの成果（探索期間のみ、目安）",
           f"当てはめ {len(A)}件（強い {int(y.sum())}件）。1件抜きの AUC {roc_auc_score(y, loo):.2f}。係数: "
           + "  ".join(f"{f} {c:+.2f}" for f, c in zip(FE, lr.coef_[0])),
           f"全事象 {len(F):,}件を点数で3等分（枠＝終値から ±1ATR、スプレッドなし。Net R＝RR 1:1、コスト込み）:"]
    q = F.s.quantile([1 / 3, 2 / 3]).to_numpy()
    for lab, g in (("下位", F[F.s <= q[0]]), ("中位", F[(F.s > q[0]) & (F.s <= q[1])]), ("上位", F[F.s > q[1]])):
        lo, hi = LT.boot_ci(g.br_1_1, g.date, rng)
        l2, h2 = LT.boot_ci(g.net, g.date, rng)
        out.append(f"- {lab}: {len(g)}件  枠 {g.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  Net R {g.net.mean():+.3f}（{l2:+.3f}〜{h2:+.3f}）")
    out.append("- 順位相関（点数と枠）: " + "  ".join(f"{s} ρ {stats.spearmanr(g.s, g.br_1_1)[0]:+.3f}（p {stats.spearmanr(g.s, g.br_1_1)[1]:.2f}）"
                                             for s, g in F.groupby("sym", sort=False)))
    (DIR / "round1_score.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
