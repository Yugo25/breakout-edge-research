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


def _eurusd_2026():
    from breakout.data import h1_path, load_bars
    bars = load_bars(h1_path("EURUSD"))
    return [b for b in bars if b["t"] >= 1767225600]          # 2026-01-01〜


def test_active_lines_contain_every_break_line():
    """active_lines（2026-12-06、RP-012）：detect の確定ブレイクの線は、その足 b の「成り立っている線」の一覧に必ず入る。"""
    bars = _eurusd_2026()
    ev, _ = R.detect(bars)
    al = R.active_lines(bars)
    have = {(x["b"], x["dir"], round(x["L"], 8), x["s1"], x["s2"]) for x in al}
    assert len(ev) > 10
    for e in ev:
        assert (e["b"], e["dir"], round(e["L"], 8), e["s1"], e["s2"]) in have


def test_active_lines_do_not_use_bar_b():
    """足 b の一覧は、足 b 以降の値を変えても変わらない（足 b−1 までの値だけで決まる）。"""
    bars = _eurusd_2026()
    al = R.active_lines(bars)
    b0 = al[len(al) // 2]["b"]
    cut = [dict(x) for x in bars[:b0 + 1]]
    cut[b0].update(h=cut[b0]["h"] * 1.01, l=cut[b0]["l"] * 0.99, c=cut[b0]["c"] * 1.005)
    a = sorted((x["dir"], x["L"], x["s1"], x["s2"]) for x in al if x["b"] == b0)
    b = sorted((x["dir"], x["L"], x["s1"], x["s2"]) for x in R.active_lines(cut) if x["b"] == b0)
    assert a and a == b
