"""RP-004 §4.8：形の点数の確認（第6回、未見の30件）の判定。事前に決めた分析だけを行う。

使い方: python3 studies/04-rp004-break-quality/pipeline/quality_score_check.py
出力:   studies/04-rp004-break-quality/results/quality_review/round6_analysis.out
基準：「迷う」を除いて、点数（回答前に記録した score）と本人の「続伸しない形」の AUC が 0.75以上。
復元抽出（2,000回）の95%信頼区間も示す（「続伸しない形」が0件になった抽出は数えない）。
参考として、迷うを中間（続伸する形 0・迷う 0.5・続伸しない形 1）にした順位相関（Spearman）も示す。
"""
import numpy as np
import pandas as pd
from common import RESULTS, SEED
from scipy.stats import spearmanr

D = RESULTS / "quality_review"


def auc(s, y):
    s, y = np.asarray(s), np.asarray(y)
    pos, neg = s[y == 1], s[y == 0]
    if len(pos) == 0 or len(neg) == 0:
        return float("nan")
    return float(np.mean([(p > q) + 0.5 * (p == q) for p in pos for q in neg]))


def main():
    m = pd.read_csv(D / "round6_key.csv").merge(pd.read_csv(D / "round6_answers.csv"), on="id")
    assert len(m) == 30
    x = m[m["verdict"] != "maybe"]
    y = (x["verdict"] == "ng").astype(int).to_numpy()
    s = x["score"].to_numpy()
    a = auc(s, y)
    rng = np.random.default_rng(SEED)
    bs = [auc(s[i], y[i]) for i in (rng.integers(0, len(x), len(x)) for _ in range(2000))]
    bs = np.array([v for v in bs if not np.isnan(v)])
    lo, hi = np.percentile(bs, [2.5, 97.5])
    vc = m["verdict"].value_counts()
    rho, p = spearmanr(m["score"], m["verdict"].map(dict(ok=0, maybe=0.5, ng=1)))
    out = [f"形の点数の確認（第6回、未見の30件）：続伸する形 {vc.get('ok', 0)}・続伸しない形 {vc.get('ng', 0)}・迷う {vc.get('maybe', 0)}",
           f"AUC（迷うを除く {len(x)}件、続伸しない形 {int(y.sum())}件）= {a:.2f}（復元抽出の95%区間 {lo:.2f}〜{hi:.2f}、"
           f"続伸しない形を含む抽出 {len(bs)}/2000 回）",
           f"判定（事前の基準 AUC 0.75以上）：{'通過' if a >= 0.75 else '不通過'}",
           f"参考：迷うを中間にした順位相関 ρ = {rho:.2f}（p = {p:.4f}、30件）",
           "", "層ごと（点数の範囲）："]
    for lay, g in m.groupby("layer", sort=False):
        vc = g["verdict"].value_counts()
        out.append(f"  {lay}: 点数 {g['score'].min():.2f}〜{g['score'].max():.2f}  続伸する形 {vc.get('ok', 0)}・迷う {vc.get('maybe', 0)}・続伸しない形 {vc.get('ng', 0)}")
    (D / "round6_analysis.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
