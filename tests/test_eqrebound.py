"""R6 v1.1 の 1h 検出（eqrebound、rebound-v6 を Pine から写したもの。2026-11-24）の検査。"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/09-eq-break-method/pipeline"))
from breakout import eqrebound as R  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402


def test_matches_recorded_oanda_eurusd_breaks():
    """2026-11-18 の元の Python が OANDA:EURUSD 1h で出した43件（時刻・向き・線・2つのスイング）と完全に一致する。"""
    import r6_check
    assert r6_check.main()


def test_atr_matches_tradingview_sma_of_true_range():
    H = np.array([2.0, 3.0, 2.5] + [2.0] * 13)
    L = np.array([1.0, 1.5, 1.0] + [1.0] * 13)
    C = np.array([1.5, 2.5, 1.2] + [1.5] * 13)
    a = R._atr(H, L, C, 14)
    tr = [1.0, 1.5, 1.5] + [max(1.0, abs(2.0 - c), abs(1.0 - c)) for c in [1.2] + [1.5] * 12]
    assert np.isnan(a[12]) and abs(a[13] - np.mean(tr[:14])) < 1e-12


def test_tp_cap_limits_target():
    """tp_cap：決めた TP がこれより遠ければ 入値＋tp_cap×R にする（R6 v1.1 の既定 3R）。"""
    from test_exec_v2 import _eq17_case
    r, _, _ = _eq17_case(lead_min=5)                 # TP の水準なし → 既定 2R
    assert abs(r["rr"] - 2.0) < 1e-9
    import test_exec_v2 as T
    old = dict(X.P_EXEC)
    try:
        X.P_EXEC.update(rr_default=5.0, tp_cap=3.0)
        r, _, _ = T._eq17_case(lead_min=5)
        assert abs(r["rr"] - 3.0) < 1e-9 and r["tp_type"] == "上限"
    finally:
        X.P_EXEC.clear()
        X.P_EXEC.update(old)


def test_sl_min_widens_narrow_stop():
    """sl_min_abs：構造から決めた SL がこれより狭ければ、入値からこの幅に広げて入る（2026-11-24 本人）。"""
    import test_exec_v2 as T
    r0, _, _ = T._eq17_case(lead_min=5)
    old = dict(X.P_EXEC)
    try:
        X.P_EXEC.update(sl_min_abs=(r0["R"] + 1.0))
        r, _, _ = T._eq17_case(lead_min=5)
        assert r["sl_type"] == "最低幅" and abs(r["R"] - (r0["R"] + 1.0)) < 1e-9 and r["j"] == r0["j"]
    finally:
        X.P_EXEC.clear()
        X.P_EXEC.update(old)
