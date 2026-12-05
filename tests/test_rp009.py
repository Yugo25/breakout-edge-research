"""RP-009（studies/12-rp009-htf-break-bias）の Y_dir（+1R と −1R のどちらに先に届くか）の検査。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/12-rp009-htf-break-bias/pipeline"))
from run import y_dir  # noqa: E402


def series(highs, lows, close0=100.0):
    h = np.array([close0] + highs, float)
    l_ = np.array([close0] + lows, float)
    c = np.full(len(h), close0)
    t = np.arange(len(h)) * 60.0
    return h, l_, c, t


def test_up_first():
    h, l_, c, t = series([100.5, 101.2, 100.0], [99.8, 99.5, 98.5])
    assert y_dir(h, l_, c, t, 0, 1.0) == 1.0


def test_down_first():
    h, l_, c, t = series([100.5, 101.2], [98.9, 99.5])
    assert y_dir(h, l_, c, t, 0, 1.0) == 0.0


def test_same_bar_is_half_and_none_is_nan():
    h, l_, c, t = series([101.0], [99.0])
    assert y_dir(h, l_, c, t, 0, 1.0) == 0.5
    h, l_, c, t = series([100.5, 100.4], [99.6, 99.7])
    assert np.isnan(y_dir(h, l_, c, t, 0, 1.0))


def test_horizon_cuts_off():
    h, l_, c, t = series([100.5, 101.5], [99.6, 99.7])
    assert np.isnan(y_dir(h, l_, c, t, 0, 1.0, horizon_s=60))
