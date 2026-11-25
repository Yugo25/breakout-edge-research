"""RP-004 §4.8：本人の判断（続伸する形のすり合わせ 第1〜5回の初見140件）から、ブレイク足の形の点数の重みを決める。
成果のデータは使わない。

使い方: python3 studies/04-rp004-break-quality/pipeline/fit_quality_score.py
出力:   studies/04-rp004-break-quality/results/quality_score.json（重み・回ごとに外した交差検証の AUC）、quality_score.out

点数 = ロジスティック回帰で「本人が続伸しない形と判断する確率」:
    logit = b0 + b1·log(比) + b2·log(実体/ATR)
    比 = ブレイク方向のヒゲ（ATR）÷ AOIの価格からの抜け幅（ATR）。log の前に 0.02 で下を切る。
「迷う」と、再出題の2回目は除く。
"""
import json

import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import RESULTS

D = RESULTS / "quality_review"
FLOOR = 0.02


def auc(s, y):
    s, y = np.asarray(s), np.asarray(y)
    pos, neg = s[y == 1], s[y == 0]
    return float(np.mean([(p > q) + 0.5 * (p == q) for p in pos for q in neg]))


def main():
    rows = []
    for r in range(1, 6):
        k = pd.read_csv(D / f"round{r}_key.csv").merge(pd.read_csv(D / f"round{r}_answers.csv"), on="id")
        if "repeat_of" in k.columns:
            k = k[k["repeat_of"].isna()]
        rows.append(k.assign(rnd=r))
    a = pd.concat(rows, ignore_index=True)
    a = a[a["verdict"] != "maybe"].copy()
    a["y"] = (a["verdict"] == "ng").astype(int)
    a["lr"] = np.log((a["wick_brk"] * a["size"] / a["pen_mid"]).clip(FLOOR))
    a["lb"] = np.log((a["body_r"] * a["size"]).clip(FLOOR))
    X = sm.add_constant(a[["lr", "lb"]])
    fit = sm.Logit(a["y"], X).fit(disp=0)
    cv = np.zeros(len(a))
    for r in range(1, 6):
        tr = (a["rnd"] != r).to_numpy()
        m = sm.Logit(a["y"][tr], X[tr]).fit(disp=0)
        cv[~tr] = m.predict(X[~tr])
    one = sm.Logit(a["y"], sm.add_constant(a[["lr"]])).fit(disp=0)
    res = dict(n=int(len(a)), n_ng=int(a["y"].sum()),
               coef=dict(const=round(float(fit.params["const"]), 3), log_ratio=round(float(fit.params["lr"]), 3),
                         log_body_atr=round(float(fit.params["lb"]), 3)),
               se={k: round(float(v), 3) for k, v in fit.bse.items()}, p={k: round(float(v), 4) for k, v in fit.pvalues.items()},
               auc_in_sample=round(auc(fit.predict(X), a["y"]), 3), auc_leave_one_round_out=round(auc(cv, a["y"]), 3),
               auc_ratio_only=round(auc(one.predict(sm.add_constant(a[["lr"]])), a["y"]), 3), floor=FLOOR)
    (RESULTS / "quality_score.json").write_text(json.dumps(res, ensure_ascii=False, indent=1) + "\n")
    out = [f"形の点数の重み（本人の判断 {res['n']}件、続伸しない形 {res['n_ng']}件）",
           f"  logit = {res['coef']['const']} + {res['coef']['log_ratio']}·log(比) + {res['coef']['log_body_atr']}·log(実体/ATR)",
           f"  標準誤差 {res['se']}、p値 {res['p']}",
           f"  AUC：当てはめ {res['auc_in_sample']}、回ごとに外した交差検証 {res['auc_leave_one_round_out']}（比だけ {res['auc_ratio_only']}）"]
    (RESULTS / "quality_score.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
