"""第8.6版の候補（studies/06-aoi-v8-detection/pipeline/v86.py）の検査：ヒゲ先の線と、5分足の執行。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/06-aoi-v8-detection/pipeline"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import v86  # noqa: E402


def test_tip_line_picks_densest_cluster_near_line():
    # 線 100、ATR 10。ヒゲ先 100.2・100.4・100.5 が ±1.0 に集まり、106 は線から 0.25ATR より遠いので使わない
    T, n = v86.tip_line([100.2, 100.4, 100.5, 106.0], 100.0, 10.0, 0.1, 0.25)
    assert (T, n) == (100.4, 3)
    # そろうヒゲ先が1本しかなければ、検出の線のまま
    assert v86.tip_line([100.2, 106.0], 100.0, 10.0, 0.1, 0.25) == (100.0, 1)


def _m5(closes, highs=None, lows=None):
    c = np.array(closes, float)
    h = c + 0.2 if highs is None else np.array(highs, float)
    l_ = c - 0.2 if lows is None else np.array(lows, float)
    o = np.r_[c[0], c[:-1]]
    t = 1_000_000_800 + 300 * np.arange(len(c))        # 1h の境界から始まる
    return t, (h, l_, o, c)


def _run(closes, Hb, Lb, A=10.0, **over):
    t, X = _m5(closes)
    piv = np.zeros(len(closes), bool)
    return v86.exec_trade(t, X, piv, piv, 1, int(t[0]), Hb, Lb, A, 0.0, dict(v86.P86, **over))


def test_exec_trigger_sl_floor_and_tp_default():
    # 1h ブレイク足（12本）：高値 110.2・安値 99.8。確定後、3本目の5分足の終値が 110.2 を上回る → その終値で入る
    brk = [100, 102, 104, 106, 108, 110, 109, 108, 107, 108, 109, 109]
    after = [109, 109.5, 111] + [112, 114, 118, 124, 130]
    r = _run(brk + after, Hb=110.2, Lb=99.8)
    assert r["skip"] == "" and r["entry"] == 111
    # 起点（1h の高値 110.2 の足のあとの最安値 106.8）は 0.6ATR より近いので、SL は 1h ブレイク足の安値 99.8
    assert abs(r["sl"] - 99.8) < 1e-9 and abs(r["tp"] - (111 + 2 * 11.2)) < 1e-9
    # 旧（floor="widen"）：入値 − 0.6ATR まで広げる
    r2 = _run(brk + after, Hb=110.2, Lb=99.8, floor="widen")
    assert abs(r2["sl"] - 105.0) < 1e-9 and abs(r2["tp"] - 123.0) < 1e-9 and r2["res"] == "TP"


def test_exec_skips_on_negation_and_timeout():
    brk = [100, 102, 104, 106, 108, 110, 109, 108, 107, 108, 109, 109]
    neg = _run(brk + [105, 101, 99, 111], Hb=110.2, Lb=99.8)
    assert neg["skip"] == "否定"
    out = _run(brk + [109] * 40, Hb=110.2, Lb=99.8)
    assert out["skip"] == "タイムアウト"


def test_exec_origin_is_low_after_the_hour_high():
    # 1h ブレイク足：8本目で高値 110.2、そのあと 104 まで押して確定。確定後の1本目は高値 110.5 までヒゲで越えるが終値は下、
    # 2本目の終値で抜ける。起点は「1h の高値の足のあとの最安値」103.8 で、確定後のヒゲの足（110.5）のあとの押しではない
    brk = [100, 102, 104, 106, 108, 109, 109.5, 110, 107, 105, 104, 106]
    highs = [c + 0.2 for c in brk] + [110.5, 112.2, 112.5, 113]
    lows = [c - 0.2 for c in brk] + [108.5, 109.5, 111.5, 112]
    closes = brk + [109, 112, 112.3, 112.8]
    t = 1_000_000_800 + 300 * np.arange(len(closes))
    c = np.array(closes, float)
    X = (np.array(highs), np.array(lows), np.r_[c[0], c[:-1]], c)
    piv = np.zeros(len(c), bool)
    r = v86.exec_trade(t, X, piv, piv, 1, int(t[0]), 110.2, 99.8, 10.0, 0.0, v86.P86)
    assert r["entry"] == 112 and abs(r["sl"] - 103.8) < 1e-9
