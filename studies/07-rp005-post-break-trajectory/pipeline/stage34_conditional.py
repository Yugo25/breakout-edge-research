"""RP-005 段階3・4：条件つきの LGM（学習：2015〜2022年の AOI 事象）と、評価期間での予測（1回だけ）。

段階3：ドリフト（y）と拡大（z）の LGM の水準・変化を、AOI（成分）・ブレイク足（成分）・文脈（統制）に回帰する。
        まとまりごとの成分の経路と R²。区間は日単位の復元抽出（B_FIT 回）。成分の経路は 0 以上の量なので、
        区間は上に偏る。説明するかの判断は段階4（学習に使っていない年）で行う。
段階4：学習期間の係数で、評価期間（2025-01〜2026-04、2026-09〜）の事象の水準を予測し、実現値と比べる。関門 G1〜G3。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/stage34_conditional.py
出力:   studies/07-rp005-post-break-trajectory/results/stage34.out、stage34_paths.csv、stage34_eval.csv、work/rp005/predictions.csv
"""
import numpy as np
import pandas as pd
from scipy import stats

from common import (AOI_COLS, B_EVAL, B_FIT, BAR_COLS, CTX_NUM, RESULTS, SEED, TABLE, TRAIN_YEARS, WORK, Y_COLS,
                    Z_COLS)
from lgm import LGM

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def design(T, tr):
    """標準化した説明変数（学習期間の平均・標準偏差、欠損は学習期間の中央値）と、まとまりごとの列の位置。"""
    X = T[AOI_COLS + BAR_COLS + CTX_NUM].astype(float).copy()
    X = X.fillna(X[tr].median())
    X = (X - X[tr].mean()) / X[tr].std()
    for s in ("2_asia", "3_london", "4_ny_am", "5_ny_pm"):            # 基準は 1_ny_close
        X[f"sess_{s}"] = (T["sess"] == s).astype(float)
    X["sym_eur"] = (T["sym"] == "EURUSD").astype(float)
    for c in [c for c in X.columns if c.startswith(("sess_", "sym_"))]:
        X[c] = (X[c] - X.loc[tr, c].mean()) / X.loc[tr, c].std()
    cols = list(X.columns)
    blocks = {"AOI": [cols.index(c) for c in AOI_COLS], "BAR": [cols.index(c) for c in BAR_COLS],
              "CTX": [i for i, c in enumerate(cols) if c not in AOI_COLS + BAR_COLS]}
    return X.to_numpy(), cols, blocks


def winsorize(T, T0):
    """計画 §4.1：学習期間の全群（事象・ランダム・ただの高値）をまとめた 0.5%・99.5% 点で丸める（段階1 と同じ）。"""
    tr0 = T0["year"].isin(list(TRAIN_YEARS))
    for c in Y_COLS:
        lo, hi = T0.loc[tr0, c].quantile([0.005, 0.995])
        T[c] = T[c].clip(lo, hi)
    return T


def spearman_ci(x, y, g, rng, b=B_EVAL):
    x, y = np.asarray(x), np.asarray(y)
    codes = pd.factorize(np.asarray(g))[0]
    idx = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    est = stats.spearmanr(x, y)[0]
    bs = []
    for _ in range(b):
        ii = np.concatenate([idx[j] for j in rng.integers(0, len(idx), len(idx))])
        bs.append(stats.spearmanr(x[ii], y[ii])[0])
    return est, *np.percentile(bs, [2.5, 97.5]), np.asarray(bs)


def main():
    rng = np.random.default_rng(SEED)
    T0 = pd.read_csv(TABLE, low_memory=False)
    T = T0[T0["grp"] == "AOI"].reset_index(drop=True)
    tr = T["year"].isin(list(TRAIN_YEARS)).to_numpy()
    T = winsorize(T, T0)
    X, cols, blocks = design(T, tr)
    sub = {"CTX": blocks["CTX"], "CTX+BAR": blocks["CTX"] + blocks["BAR"],
           "CTX+AOI": blocks["CTX"] + blocks["AOI"], "FULL": list(range(X.shape[1]))}
    say("# RP-005 段階3・4：条件つきの LGM と、評価期間での予測")
    say(f"AOI 事象：学習 {tr.sum():,}件（2015〜2022年）、評価 {(~tr).sum():,}件（2025-01〜2026-04、2026-09〜）。"
        f"説明変数 {X.shape[1]}（AOI {len(blocks['AOI'])}・ブレイク足 {len(blocks['BAR'])}・文脈 {len(blocks['CTX'])}）")
    path_rows, eval_rows = [], []
    preds = T[["sym", "b", "d", "date", "year", "ret24", "ret8", "logrange24", "exec_net", "exec_net0"]].copy()
    preds["train"] = tr
    dates_tr = T.loc[tr, "date"].to_numpy()
    for out, ycols in (("drift", Y_COLS), ("expansion", Z_COLS)):
        Y = T[ycols].to_numpy()
        lab = "ドリフト（D：1時間あたり ATR）" if out == "drift" else "拡大（E：log 値幅）"
        say()
        say(f"## 段階3：{lab}")
        fits = {k: LGM().fit(Y[tr], X[tr][:, c]) for k, c in sub.items()}
        full = fits["FULL"]
        ex = full.explained(X[tr], blocks)
        say(f"- 水準の R²：{ex['R2_F']:.3f}（文脈だけ {fits['CTX'].explained(X[tr][:, sub['CTX']], {})['R2_F']:.3f}、"
            f"文脈+ブレイク足 {fits['CTX+BAR'].explained(X[tr][:, sub['CTX+BAR']], {})['R2_F']:.3f}、"
            f"文脈+AOI {fits['CTX+AOI'].explained(X[tr][:, sub['CTX+AOI']], {})['R2_F']:.3f}）。変化の R²：{ex['R2_G']:.3f}")
        say(f"- 水準の残差分散 ψ = {full.Psi[0, 0]:.4f}、変化の残差分散 {full.Psi[1, 1]:.4f}")
        # 日単位の復元抽出（学習期間）
        codes = pd.factorize(dates_tr)[0]
        idx = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
        Ytr, Xtr = Y[tr], X[tr]
        bs = []
        for _ in range(B_FIT):
            ii = np.concatenate([idx[j] for j in rng.integers(0, len(idx), len(idx))])
            m = LGM().fit(Ytr[ii], Xtr[ii], th0=full.th)
            e = m.explained(Xtr[ii], blocks)
            e.update({f"g_{c}": v for c, v in zip(cols, m.G[0])})
            bs.append(e)
        bs = pd.DataFrame(bs)
        say("| 潜在変数 | まとまり | 成分の経路 | 95% 区間（上に偏る） |")
        say("|---|---|---|---|")
        for j, nm in ((0, "F"), (1, "G")):
            for bn in blocks:
                k = f"path_{nm}_{bn}"
                lo, hi = np.percentile(bs[k], [2.5, 97.5])
                say(f"| {'水準' if nm == 'F' else '変化'} | {bn} | {ex[k]:.3f} | {lo:.3f}〜{hi:.3f} |")
                path_rows.append(dict(outcome=out, latent=nm, block=bn, path=ex[k], lo=lo, hi=hi))
        say()
        say("水準への係数（標準化した説明変数 1SD あたり）。区間が 0 を含まないものだけ")
        for i, c in enumerate(cols):
            lo, hi = np.percentile(bs[f"g_{c}"], [2.5, 97.5])
            path_rows.append(dict(outcome=out, latent="F", block="coef", var=c, path=full.G[0, i], lo=lo, hi=hi))
            if lo > 0 or hi < 0:
                say(f"- {c}: {full.G[0, i]:+.4f}（{lo:+.4f}〜{hi:+.4f}）")

        # ── 段階4：評価期間（1回だけ）
        say()
        say(f"## 段階4：{lab}（評価期間 {(~tr).sum():,}件）")
        real = T.loc[~tr, "ret24"].to_numpy() if out == "drift" else T.loc[~tr, "logrange24"].to_numpy()
        reallab = "24時間後の値動き（ATR、丸めなし）" if out == "drift" else "24時間の値幅（log ATR）"
        g = T.loc[~tr, "date"].to_numpy()
        res = {}
        for k, c in sub.items():
            p = fits[k].predict(X[~tr][:, c])[:, 0]
            preds.loc[~tr, f"pred_{out}_{k}"] = p
            preds.loc[tr, f"pred_{out}_{k}"] = fits[k].predict(X[tr][:, c])[:, 0]
            est, lo, hi, bsr = spearman_ci(p, real, g, np.random.default_rng(SEED))
            res[k] = (est, bsr)
            say(f"- {k}：予測と {reallab} の順位相関 {est:+.3f}（{lo:+.3f}〜{hi:+.3f}）")
            eval_rows.append(dict(outcome=out, model=k, stat="spearman", est=est, lo=lo, hi=hi, n=len(p)))
        for a, b_ in (("FULL", "CTX"), ("CTX+BAR", "CTX"), ("FULL", "CTX+BAR")):
            dd = res[a][1] - res[b_][1]
            lo, hi = np.percentile(dd, [2.5, 97.5])
            say(f"- 上乗せ {a} − {b_}：{res[a][0] - res[b_][0]:+.3f}（{lo:+.3f}〜{hi:+.3f}）")
            eval_rows.append(dict(outcome=out, model=f"{a}-{b_}", stat="spearman_diff", est=res[a][0] - res[b_][0],
                                  lo=lo, hi=hi, n=len(real)))
        # 3分位（評価期間の予測の分布で切る）
        p = preds.loc[~tr, f"pred_{out}_FULL"].to_numpy()
        q = pd.qcut(p, 3, labels=["下", "中", "上"])
        E = T.loc[~tr].assign(q=np.asarray(q), real=real)
        say(f"- FULL の予測の3分位ごとの {reallab}：" + "、".join(
            f"{k} {E.loc[E['q'] == k, 'real'].mean():+.3f}（{(E['q'] == k).sum()}件）" for k in ("下", "中", "上")))
        if out == "drift":
            say("- 同じ3分位ごとの 24時間後にブレイク方向にある割合：" + "、".join(
                f"{k} {(E.loc[E['q'] == k, 'real'] > 0).mean():.1%}" for k in ("下", "中", "上")))
            # 上 − 下 の差の区間
            codes = pd.factorize(E["date"])[0]
            idx = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
            rv, qv = E["real"].to_numpy(), E["q"].to_numpy()
            bsd = []
            r2 = np.random.default_rng(SEED)
            for _ in range(B_EVAL):
                ii = np.concatenate([idx[j] for j in r2.integers(0, len(idx), len(idx))])
                bsd.append(rv[ii][qv[ii] == "上"].mean() - rv[ii][qv[ii] == "下"].mean())
            est = rv[qv == "上"].mean() - rv[qv == "下"].mean()
            lo, hi = np.percentile(bsd, [2.5, 97.5])
            say(f"- 上 − 下：{est:+.3f}（{lo:+.3f}〜{hi:+.3f}）")
            eval_rows.append(dict(outcome=out, model="FULL", stat="tercile_top_minus_bottom", est=est, lo=lo, hi=hi, n=len(rv)))
            # 5分足の執行（第8.6版の候補、コスト込み・コストなし）
            for col, cl in (("exec_net", "コスト込み"), ("exec_net0", "コストなし")):
                s = E[E[col].notna()]
                say(f"- 5分足の執行（第8.6版の候補、{cl}、R）の3分位ごとの平均：" + "、".join(
                    f"{k} {s.loc[s['q'] == k, col].mean():+.3f}（{(s['q'] == k).sum()}件）" for k in ("下", "中", "上")))
                for k in ("下", "中", "上"):
                    eval_rows.append(dict(outcome="exec", model=col, stat=f"tercile_{k}",
                                          est=s.loc[s["q"] == k, col].mean(), n=int((s["q"] == k).sum())))
    pd.DataFrame(path_rows).to_csv(RESULTS / "stage34_paths.csv", index=False, float_format="%.6g")
    pd.DataFrame(eval_rows).to_csv(RESULTS / "stage34_eval.csv", index=False, float_format="%.6g")
    preds.to_csv(WORK / "predictions.csv", index=False)
    (RESULTS / "stage34.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
