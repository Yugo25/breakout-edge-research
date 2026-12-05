"""RP-011（studies/14-rp011-short-horizon-bias）の first_times（1分足で ±kA に最初に届いた分）の検査。"""
import importlib.util
from pathlib import Path

import numpy as np

_p = Path(__file__).resolve().parents[1] / "studies/14-rp011-short-horizon-bias/pipeline/run.py"
_s = importlib.util.spec_from_file_location("rp011_run", _p)
R = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R)


def minutes(highs, lows, t0=0.0):
    n = len(highs)
    return dict(t=t0 + 60.0 * np.arange(n), h=np.array(highs, float), l=np.array(lows, float))


def test_long_up_first_and_short_mirror():
    m = minutes([100.2, 100.8, 101.1, 100.0], [99.9, 99.7, 99.6, 98.0])
    up, dn = R.first_times(m, np.array([0.0]), np.array([0]), np.array([100.0]), np.array([1.0]), 1, 1.0)
    assert up[0] == 2.0 and dn[0] == 3.0
    up, dn = R.first_times(m, np.array([0.0]), np.array([0]), np.array([100.0]), np.array([1.0]), -1, 1.0)
    assert up[0] == 3.0 and dn[0] == 2.0          # 売り：下の −1 が「上」（抜けた向き）


def test_window_cut_by_minutes():
    m = minutes([100.2] * 5 + [101.5], [99.9] * 6)
    up, dn = R.first_times(m, np.array([0.0]), np.array([0]), np.array([100.0]), np.array([1.0]), 1, 1.0, wmax=5)
    assert np.isinf(up[0]) and np.isinf(dn[0])
