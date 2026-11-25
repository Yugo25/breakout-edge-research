"""RP-005 段階2：AOI・ブレイク足を因子として表せるか（1因子の CFA、学習期間の AOI 事象、成果は使わない）。

基準（Hu & Bentler, 1999）：CFI ≥ .95、RMSEA ≤ .06、SRMR ≤ .08、標準化負荷がすべて同じ向きで |λ| ≥ .50。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/stage2_measurement.py
出力:   studies/07-rp005-post-break-trajectory/results/stage2.out
"""
import numpy as np
import pandas as pd
import semopy

from common import AOI_COLS, BAR_COLS, RESULTS, TABLE, TRAIN_YEARS

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def srmr(model, X):
    S = np.corrcoef(X.T)
    Sig = model.calc_sigma()[0]
    d = np.sqrt(np.diag(Sig))
    R = Sig / np.outer(d, d)
    iu = np.tril_indices(len(S), -1)
    return float(np.sqrt(np.mean((S - R)[iu] ** 2)))


def cfa(name, cols, D):
    X = D[cols].astype(float)
    X = (X - X.mean()) / X.std()
    desc = f"{name} =~ " + " + ".join(cols)
    m = semopy.Model(desc)
    m.fit(X)
    st = semopy.calc_stats(m).T.iloc[:, 0]
    est = m.inspect(std_est=True)
    lo = est[(est["op"] == "~") & (est["rval"] == name)].set_index("lval")["Est. Std"]
    sr = srmr(m, X.to_numpy())
    say(f"## {name}（{len(cols)}指標、学習期間の AOI 事象 {len(X):,}件）")
    say(f"χ²({int(st['DoF'])}) = {st['chi2']:.1f}、CFI {st['CFI']:.3f}、TLI {st['TLI']:.3f}、RMSEA {st['RMSEA']:.3f}、SRMR {sr:.3f}")
    say("標準化負荷: " + "、".join(f"{c} {lo[c]:+.2f}" for c in cols))
    same = (np.sign(lo) == np.sign(lo.iloc[0])).all()
    ok = st["CFI"] >= .95 and st["RMSEA"] <= .06 and sr <= .08 and same and (lo.abs() >= .5).all()
    say(f"判定: {'因子として成り立つ' if ok else '因子として成り立たない → 成分で表す'}")
    say()
    say("相関（ピアソン）")
    say(X.corr().round(2).to_string())
    say()
    return ok


def main():
    T = pd.read_csv(TABLE, low_memory=False)
    D = T[(T["grp"] == "AOI") & T["year"].isin(list(TRAIN_YEARS))].copy()
    D = D.fillna(D.median(numeric_only=True))
    say("# RP-005 段階2：測定モデル（1因子の CFA、最尤法、semopy）")
    say()
    cfa("AOI", AOI_COLS, D)
    cfa("BAR", BAR_COLS, D)
    (RESULTS / "stage2.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
