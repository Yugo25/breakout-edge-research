"""潜在成長モデル（LGM）の最尤推定（RP-005 §5）。自前の実装で、外部の SEM ソフトを使わない。

モデル（指標 p=6、潜在変数 2：水準 F と変化 G）
    y_i = Λ η_i + ε_i,   η_i = α + Γ x_i + ζ_i,   ζ ~ N(0, Ψ),   ε ~ N(0, Θ)（Θ は対角）
    Λ = [1, λ_k]。主：λ は固定（区切りの中点の対数を 0〜1 にそろえた値 LAM_LOG。初めの1時間＝0、12〜24時間＝1）
    感度分析：λ_1 = 0、λ_p = 1 で、λ_2..λ_{p-1} を自由にする（形を決めない成長。Meredith & Tisak, 1990）。
    変化の分散が小さいと、自由な λ は識別が弱く（局所解が出る）、分散の検定も崩れることを、模擬データで確かめた（計画 v0.2）。
    観測の切片は 0 に固定する。
    条件つき（x あり）のとき、Γ x_i が潜在変数を説明する部分。x のまとまり（成分）の重み w と経路 β の積は Γ の行に等しい。

尤度（x を与えたときの y の条件つき分布）
    −2 log L / N = log|Σ| + tr(Σ⁻¹ S_r) + p log 2π,   S_r = (1/N) Σ (y_i − μ_i)(y_i − μ_i)'
    Σ = Λ Ψ Λ' + Θ,  μ_i = Λ (α + Γ x_i)
Ψ はコレスキー分解で、Θ は対数でパラメータ化し、正定値を保つ（分散が 0 の境界は近似的に到達する）。
"""
import numpy as np
from scipy import optimize, stats

P = 6
_MID = np.array([0.5, 1.5, 3.0, 6.0, 10.0, 18.0])               # 区切り (0,1] … (12,24] の中点（時間）
LAM_LOG = np.log(_MID / _MID[0]) / np.log(_MID[-1] / _MID[0])


class LGM:
    def __init__(self, free_var=True, free_lam=False):
        self.free_var = free_var       # False：水準の分散と共分散を 0 に固定（分散の検定の制約モデル）
        self.free_lam = free_lam       # True：λ_2..λ_5 を自由に推定する（感度分析）
        self.n_lam = P - 2 if free_lam else 0

    # ── 数値で最適化するのは共分散の側だけ：ψ（コレスキー 3）、λ（自由にする場合 4）、log θ(6)。
    #    α と Γ は、Σ を与えれば閉じた形で決まる（成長曲線モデルの一般化最小二乗。Potthoff & Roy, 1964）：
    #    C = (X̃'X̃)⁻¹ X̃'Y Σ⁻¹ Λ (Λ'Σ⁻¹Λ)⁻¹、X̃ = [1, X]、C の1行目が α'、残りが Γ'。
    def _cov(self, th):
        c = th[0:3]
        lam = th[3:3 + self.n_lam]
        lt = th[3 + self.n_lam:3 + self.n_lam + P]
        Lc = np.array([[c[0], 0.0], [c[1], c[2]]]) if self.free_var else np.array([[0.0, 0.0], [0.0, c[2]]])
        Psi = Lc @ Lc.T
        Lam = np.column_stack([np.ones(P), np.r_[0.0, lam, 1.0] if self.free_lam else LAM_LOG])
        return Psi, Lam, np.exp(lt)

    def _coef(self, Sig, Lam):
        SiL = np.linalg.solve(Sig, Lam)
        return self._Pols @ SiL @ np.linalg.inv(Lam.T @ SiL)

    def _nll(self, th):
        Psi, Lam, theta = self._cov(th)
        Sig = Lam @ Psi @ Lam.T + np.diag(theta)
        sign, ld = np.linalg.slogdet(Sig)
        if sign <= 0:
            return 1e10
        C = self._coef(Sig, Lam)
        R = self._Y - self._Xt @ C @ Lam.T
        S = R.T @ R / len(R)
        return ld + np.trace(np.linalg.solve(Sig, S))

    def fit(self, Y, X=None, th0=None):
        Y = np.asarray(Y, float)
        N = len(Y)
        Xt = np.ones((N, 1)) if X is None else np.column_stack([np.ones(N), np.asarray(X, float)])
        self._Y, self._Xt = Y, Xt
        self._Pols = np.linalg.lstsq(Xt, Y, rcond=None)[0]
        q = Xt.shape[1] - 1
        if th0 is None:
            v = Y.var(0)
            th0 = np.r_[np.sqrt(0.1 * v.mean()), 0.0, np.sqrt(0.1 * v.mean()), np.linspace(0.2, 0.8, self.n_lam),
                        np.log(0.8 * v)]
        r = optimize.minimize(self._nll, th0, method="L-BFGS-B", options=dict(maxiter=5000))
        self.th, self.q, self.N, self.f, self.ok = r.x, q, N, r.fun, r.success
        self.Psi, self.Lam, self.theta = self._cov(r.x)
        self.Sigma = self.Lam @ self.Psi @ self.Lam.T + np.diag(self.theta)
        C = self._coef(self.Sigma, self.Lam)
        self.a, self.G = C[0], C[1:].T
        self.nll = 0.5 * N * (self.f + P * np.log(2 * np.pi))
        del self._Y, self._Xt, self._Pols
        return self

    def n_par(self):
        return 2 + 2 * self.q + (3 if self.free_var else 1) + self.n_lam + P

    # ── 無条件のモデルの適合（飽和モデル・独立モデルとの比較）
    def fit_indices(self, Y):
        Y = np.asarray(Y, float)
        N = len(Y)
        m, S = Y.mean(0), np.cov(Y.T, bias=True)
        mu = self.Lam @ self.a

        def F(Sig, mu_):
            dm = m - mu_
            return (np.linalg.slogdet(Sig)[1] + np.trace(np.linalg.solve(Sig, S))
                    + dm @ np.linalg.solve(Sig, dm) - np.linalg.slogdet(S)[1] - P)
        chi = N * F(self.Sigma, mu)
        df = P * (P + 3) // 2 - self.n_par()
        chib = N * F(np.diag(np.diag(S)), m)
        dfb = P * (P + 3) // 2 - 2 * P
        cfi = 1 - max(chi - df, 0) / max(chib - dfb, chi - df, 1e-12)
        tli = (chib / dfb - chi / df) / (chib / dfb - 1)
        rmsea = np.sqrt(max(chi - df, 0) / (df * (N - 1)))
        d = np.sqrt(np.diag(S))
        res = (S - self.Sigma) / np.outer(d, d)
        iu = np.tril_indices(P)
        srmr = np.sqrt(np.mean(res[iu] ** 2))
        return dict(chi2=chi, df=df, p=stats.chi2.sf(chi, df), cfi=cfi, tli=tli, rmsea=rmsea, srmr=srmr)

    # ── 条件つきのモデル：潜在変数ごとの説明の大きさ
    def explained(self, X, blocks):
        """X（標準化済み）と、列の位置のまとまり {名前: [列]} から、潜在変数ごとの R² と、まとまりごとの成分の経路。

        成分の経路 = sd(X_B γ_B) / sd(潜在変数の全体)。全体の分散 = var(Γx) + ψ。
        """
        X = np.asarray(X, float)
        out = {}
        for j, name in enumerate(("F", "G")):
            fit = X @ self.G[j]
            vt = fit.var() + self.Psi[j, j]
            out[f"R2_{name}"] = fit.var() / vt if vt > 0 else np.nan
            for bn, cols in blocks.items():
                out[f"path_{name}_{bn}"] = (X[:, cols] @ self.G[j, cols]).std() / np.sqrt(vt) if vt > 0 else np.nan
        return out

    def predict(self, X):
        return np.asarray(X, float) @ self.G.T + self.a


def lr_var_test(Y):
    """水準の分散（と共分散）が 0 かの尤度比検定。境界の検定なので 0.5χ²(1) + 0.5χ²(2) の混合で p 値を出す。
    制約モデルは、初期値を2通り（既定・全体のモデルの推定値）で当てはめ、尤度の高い方を使う。"""
    full = LGM().fit(Y)
    r1, r2 = LGM(free_var=False).fit(Y), LGM(free_var=False).fit(Y, th0=full.th)
    rest = r1 if r1.nll < r2.nll else r2
    lr = max(0.0, 2 * (rest.nll - full.nll))
    p = 0.5 * stats.chi2.sf(lr, 1) + 0.5 * stats.chi2.sf(lr, 2)
    return full, lr, p
