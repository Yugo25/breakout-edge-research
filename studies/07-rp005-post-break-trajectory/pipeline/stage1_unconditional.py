"""RP-005 段階1：無条件の LGM（群ごと。探索期間のすべての事象）。

ドリフト（y：1時間あたりの方向つきの値動き）と拡大（z：時間をそろえた値幅の対数）のそれぞれに、
水準（D・E）と変化（ΔD・ΔE）の2つの潜在変数を置き、群（AOI・RND・MOM）ごとに当てはめる。
差の区間は、事象の日付で復元抽出する（ランダム・ただの高値は、対になった事象の日付で一緒に抽出するので、対の比較になる）。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/stage1_unconditional.py
出力:   studies/07-rp005-post-break-trajectory/results/stage1.out、stage1.csv
"""
import numpy as np
import pandas as pd

from common import B_FIT, RESULTS, SEED, TABLE, TRAIN_YEARS, Y_COLS, Z_COLS
from lgm import LAM_LOG, LGM, lr_var_test

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def load():
    T = pd.read_csv(TABLE, low_memory=False)
    # ランダム・ただの高値は、対になった事象の日付を持たせる（日単位の復元抽出で一緒に動かす）
    ev_date = T[T["grp"] == "AOI"].set_index(["sym", "b"])["date"]
    T["cl_date"] = T["date"]
    m = T["grp"] != "AOI"
    T.loc[m, "cl_date"] = [ev_date[(s, int(b))] for s, b in zip(T.loc[m, "sym"], T.loc[m, "event_b"])]
    # 計画 §4.1：y は学習期間の全群をまとめた 0.5%・99.5% 点で丸める（区切りごと）
    tr = T["year"].isin(list(TRAIN_YEARS))
    for c in Y_COLS:
        lo, hi = T.loc[tr, c].quantile([0.005, 0.995])
        T[c] = T[c].clip(lo, hi)
    return T


def summarize(m):
    return dict(mean_lvl=m.a[0], mean_chg=m.a[1], var_lvl=m.Psi[0, 0], var_chg=m.Psi[1, 1], cov=m.Psi[0, 1])


def main():
    T = load()
    rng = np.random.default_rng(SEED)
    say("# RP-005 段階1：無条件の LGM（探索期間、2015〜2022年・2025-01〜2026-04・2026-09〜）")
    say(f"変化の負荷（固定）: {np.round(LAM_LOG, 3).tolist()}（区切り (0,1]・(1,2]・(2,4]・(4,8]・(8,12]・(12,24] 時間）")
    say("y：1時間あたりの方向つきの値動き（ATR）。z：log（区切りの値幅 ÷ ATR ÷ √時間）。y は 0.5%・99.5% 点で丸めた")
    rows = []
    for scope in ("ALL", "XAUUSD", "EURUSD"):
        S = T if scope == "ALL" else T[T["sym"] == scope]
        dates = S.loc[S["grp"] == "AOI", "cl_date"].unique()
        idx = {g: S.index[S["grp"] == g] for g in ("AOI", "RND", "MOM")}
        by_date = {g: S.loc[idx[g]].groupby("cl_date").indices for g in idx}
        for out, cols in (("drift", Y_COLS), ("expansion", Z_COLS)):
            say()
            say(f"## {scope}・{'ドリフト（y）' if out == 'drift' else '拡大（z）'}")
            say("| 群 | 件数 | 水準の平均 | 変化の平均 | 水準の分散 | 変化の分散 | 分散=0 の検定 p | CFI | TLI | RMSEA | SRMR |")
            say("|---|---|---|---|---|---|---|---|---|---|---|")
            fits, boots = {}, {}
            for g in ("AOI", "RND", "MOM"):
                Y = S.loc[idx[g], cols].to_numpy()
                full, lr, p = lr_var_test(Y)
                fi = full.fit_indices(Y)
                fits[g] = summarize(full)
                rows.append(dict(scope=scope, outcome=out, grp=g, n=len(Y), lr=lr, p_var=p, **fits[g], **fi))
                say(f"| {g} | {len(Y):,} | {full.a[0]:+.4f} | {full.a[1]:+.4f} | {full.Psi[0, 0]:.4f} | {full.Psi[1, 1]:.4f} | "
                    f"{p:.3g} | {fi['cfi']:.3f} | {fi['tli']:.3f} | {fi['rmsea']:.3f} | {fi['srmr']:.3f} |")
            # 日単位の対の復元抽出
            Yg = {g: S.loc[idx[g], cols].to_numpy() for g in idx}
            pos = {g: {d: np.asarray(v) for d, v in by_date[g].items()} for g in idx}
            bs = {g: [] for g in idx}
            for _ in range(B_FIT):
                pick = rng.choice(dates, len(dates))
                for g in idx:
                    ii = np.concatenate([pos[g][d] for d in pick if d in pos[g]])
                    bs[g].append(summarize(LGM().fit(Yg[g][ii], th0=None)))
            for g in idx:
                boots[g] = pd.DataFrame(bs[g])
            say()
            say("差（AOI − 相手）と 95% 区間（日単位の対の復元抽出、" + f"{B_FIT}回）")
            for other in ("RND", "MOM"):
                for k, lab in (("mean_lvl", "水準の平均"), ("mean_chg", "変化の平均"), ("var_lvl", "水準の分散")):
                    dd = boots["AOI"][k] - boots[other][k]
                    lo, hi = np.percentile(dd, [2.5, 97.5])
                    say(f"- AOI − {other}・{lab}: {fits['AOI'][k] - fits[other][k]:+.4f}（{lo:+.4f}〜{hi:+.4f}）")
                    rows.append(dict(scope=scope, outcome=out, grp=f"AOI-{other}", stat=k,
                                     est=fits["AOI"][k] - fits[other][k], lo=lo, hi=hi))
            for g in idx:
                lo, hi = np.percentile(boots[g]["mean_lvl"], [2.5, 97.5])
                say(f"- {g} 水準の平均の 95% 区間: {lo:+.4f}〜{hi:+.4f}")
    # 感度分析：変化の負荷を自由にした場合（全体のみ、点推定）
    say()
    say("## 感度分析：変化の負荷を自由に推定（全体、点推定）")
    for out, cols in (("drift", Y_COLS), ("expansion", Z_COLS)):
        for g in ("AOI", "RND", "MOM"):
            Y = T.loc[T["grp"] == g, cols].to_numpy()
            m = LGM(free_lam=True).fit(Y)
            fi = m.fit_indices(Y)
            say(f"- {out}・{g}: 水準 {m.a[0]:+.4f}、変化 {m.a[1]:+.4f}、負荷 {np.round(m.Lam[:, 1], 2).tolist()}、"
                f"水準の分散 {m.Psi[0, 0]:.4f}、CFI {fi['cfi']:.3f}、RMSEA {fi['rmsea']:.3f}")
    pd.DataFrame(rows).to_csv(RESULTS / "stage1.csv", index=False, float_format="%.6g")
    (RESULTS / "stage1.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
