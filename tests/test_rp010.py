"""RP-010（studies/13-rp010-1h-break-bias）の first_hit（+kA と −kA のどちらが先か、1h 足）の検査。"""
import importlib.util
from pathlib import Path

import numpy as np

_p = Path(__file__).resolve().parents[1] / "studies/13-rp010-1h-break-bias/pipeline/run.py"
_s = importlib.util.spec_from_file_location("rp010_run", _p)
R = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R)


def arr(*x):
    return np.array(x, float)


def test_long_and_short():
    C = arr(100, 100, 100, 100, 100)
    H = arr(100, 100.5, 101.2, 100, 100)
    L = arr(100, 99.5, 99.5, 98.5, 100)
    A = np.ones(5)
    y = R.first_hit(H, L, C, A, 1, 1, 1, hz=3)
    assert y[0] == 1.0                      # 足2で +1 に先に届く
    y = R.first_hit(H, L, C, A, -1, 1, 1, hz=3)
    assert y[0] == 0.0                      # 売り：足2の高値 101.2 で −1A（逆）に先に届く


def test_same_bar_and_none_are_nan():
    C = arr(100, 100, 100, 100)
    H = arr(100, 101.5, 100, 100)
    L = arr(100, 98.5, 100, 100)
    assert np.isnan(R.first_hit(H, L, C, np.ones(4), 1, 1, 1, hz=2)[0])
    H2, L2 = arr(100, 100.2, 100.3, 100), arr(100, 99.8, 99.9, 100)
    assert np.isnan(R.first_hit(H2, L2, C, np.ones(4), 1, 1, 1, hz=2)[0])
    assert np.isnan(R.first_hit(H2, L2, C, np.ones(4), 1, 1, 1, hz=2)[-1])   # 最後の hz 本は観測できない


def test_asymmetric_target():
    C = arr(100, 100, 100, 100)
    H = arr(100, 101.5, 102.1, 100)
    L = arr(100, 99.5, 99.5, 100)
    assert R.first_hit(H, L, C, np.ones(4), 1, 2, 1, hz=3)[0] == 1.0
