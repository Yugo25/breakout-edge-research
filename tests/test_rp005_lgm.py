"""RP-005 の LGM 推定（studies/07-rp005-post-break-trajectory/pipeline/lgm.py）の検査：既知のモデルから作ったデータで、値を取り戻せること。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/07-rp005-post-break-trajectory/pipeline"))
from lgm import LAM_LOG, LGM, lr_var_test  # noqa: E402


def simulate(n, a, Psi, lam, theta, G=None, X=None, seed=0):
    rng = np.random.default_rng(seed)
    Lam = np.column_stack([np.ones(6), LAM_LOG if lam is None else np.r_[0.0, lam, 1.0]])
    eta = rng.multivariate_normal(a, Psi, n)
    if G is not None:
        eta = eta + X @ G.T
    return eta @ Lam.T + rng.normal(0, np.sqrt(theta), (n, 6))


def test_recovers_unconditional_parameters_fixed_loadings():
    a, Psi = np.array([0.3, -0.2]), np.array([[0.5, 0.1], [0.1, 0.3]])
    Y = simulate(20000, a, Psi, None, np.full(6, 0.4), seed=1)
    m = LGM().fit(Y)
    assert np.allclose(m.a, a, atol=0.03)
    assert np.allclose(m.Psi, Psi, atol=0.05)
    fi = m.fit_indices(Y)
    assert fi["df"] == 27 - 11
    assert fi["cfi"] > 0.99 and fi["rmsea"] < 0.02


def test_recovers_free_loadings_when_change_variance_is_large():
    a, Psi = np.array([0.3, -0.2]), np.array([[0.5, 0.1], [0.1, 0.3]])
    lam = np.array([0.2, 0.4, 0.6, 0.8])
    Y = simulate(20000, a, Psi, lam, np.full(6, 0.4), seed=1)
    m = LGM(free_lam=True).fit(Y)
    assert np.allclose(m.Lam[1:5, 1], lam, atol=0.05)
    assert m.fit_indices(Y)["df"] == 27 - 15


def test_recovers_regression_paths():
    rng = np.random.default_rng(2)
    X = rng.normal(size=(20000, 3))
    G = np.array([[0.4, 0.0, -0.2], [0.0, 0.3, 0.0]])
    Y = simulate(20000, np.zeros(2), np.diag([0.2, 0.2]), None, np.full(6, 0.5),
                 G=G, X=X, seed=3)
    m = LGM().fit(Y, X)
    assert np.allclose(m.G, G, atol=0.04)
    ex = m.explained(X, {"a": [0], "bc": [1, 2]})
    assert abs(ex["R2_F"] - 0.2 / 0.4) < 0.05


def test_variance_test_has_nominal_size_and_power():
    """水準の分散が 0 のデータでは、5% で棄却する割合がおおむね 5%（40回で 6回以下）。0.1 なら棄却する。"""
    theta = np.full(6, 1.0)
    rej = sum(lr_var_test(simulate(3000, np.zeros(2), np.diag([0.0, 0.05]), None, theta, seed=s))[2] < 0.05
              for s in range(40))
    assert rej <= 6
    _, _, p1 = lr_var_test(simulate(3000, np.zeros(2), np.diag([0.1, 0.05]), None, theta, seed=99))
    assert p1 < 0.001
