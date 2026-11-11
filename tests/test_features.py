"""ブレイク足の指標と、AOIの第3指標の候補（src/breakout/features.py）の検査。

仕様：docs/algorithms/features.md。実行: python3 -m pytest tests/
"""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout.features import breakbar, touch_features  # noqa: E402


def bar(o, h, l, c):
    return dict(t=0, o=o, h=h, l=l, c=c, v=0)


# AOIの価格帯 109〜110（上端 110・下端 109）
TOP, BOT = 110.0, 109.0


def test_touch_features_long():
    bars = {
        3: bar(108.0, 109.5, 107.8, 108.2),   # 価格帯に届き、手前で確定。上ヒゲ 1.3 / 値幅 1.7
        4: bar(108.2, 109.8, 108.0, 109.4),   # 価格帯の中で確定。上ヒゲ 0.4 / 1.8
        8: bar(108.5, 110.0, 108.5, 108.5),   # 手前で確定。上ヒゲ 1.5 / 1.5
    }
    f = touch_features(bars, [3, 4, 8], 1, TOP, BOT)
    assert f["t_reject_close"] == pytest.approx(2 / 3)
    assert f["t_dwell"] == pytest.approx((2 + 1) / 2)          # 連続区間 [3,4] と [8]
    assert f["t_wick"] == pytest.approx((1.3 / 1.7 + 0.4 / 1.8 + 1.0) / 3)


def test_touch_features_short_is_mirrored():
    # 売り：価格帯 109〜110 を下に抜ける。手前 = 上端より上、価格帯側のヒゲ = 下ヒゲ
    bars = {
        5: bar(111.0, 111.2, 109.5, 110.8),   # 上端より上で確定。下ヒゲ 1.3 / 1.7
        6: bar(110.8, 111.0, 109.2, 109.6),   # 価格帯の中で確定。下ヒゲ 0.4 / 1.8
    }
    f = touch_features(bars, [5, 6], -1, TOP, BOT)
    assert f["t_reject_close"] == pytest.approx(0.5)
    assert f["t_dwell"] == pytest.approx(2.0)
    assert f["t_wick"] == pytest.approx((1.3 / 1.7 + 0.4 / 1.8) / 2)


def test_touch_features_zero_range_bar_is_skipped_for_wick():
    bars = {1: bar(108.0, 109.5, 108.0, 108.5), 2: bar(109.2, 109.2, 109.2, 109.2)}
    f = touch_features(bars, [1, 2], 1, TOP, BOT)
    assert f["t_wick"] == pytest.approx(1.0 / 1.5)
    assert f["t_reject_close"] == pytest.approx(0.5)


def test_touch_features_empty():
    assert touch_features({}, [], 1, TOP, BOT) == dict(t_reject_close=None, t_dwell=None, t_wick=None)


def test_breakbar_long_and_short():
    f = breakbar(bar(109.5, 111.0, 109.0, 110.5), 1, TOP, 2.0)
    assert f["bb_body_atr"] == pytest.approx(0.5)
    assert f["bb_wick_ratio"] == pytest.approx(0.5 / 2.0)
    assert f["bb_penetration_atr"] == pytest.approx(0.25)
    g = breakbar(bar(109.5, 110.0, 108.0, 108.5), -1, BOT, 2.0)
    assert g["bb_wick_ratio"] == pytest.approx(0.5 / 2.0)
    assert g["bb_penetration_atr"] == pytest.approx(0.25)


def test_atr_window_and_core_density():
    from breakout.features import atr_window, core_density
    bars = [bar(10, 11, 9, 10), bar(10, 12, 10, 11), bar(11, 11.5, 8, 9)]
    assert atr_window(bars, 1, 2) == pytest.approx((2 + 3.5) / 2)   # 真の値幅：2、max(3.5, 0.5, 3)=3.5
    reacts = [dict(price=110.0), dict(price=109.5), dict(price=110.8)]   # 110.8 は価格帯の外（ヒゲの反応）
    assert core_density(reacts, 109.0, 110.0, 0.5) == pytest.approx(0.25 / 0.5)
    assert core_density([dict(price=110.0)], 109.0, 110.0, 0.5) is None


def test_bar_shape_long_short_and_spinning_top():
    from breakout.features import bar_shape
    # 買い：始値 100、高値 104、安値 99、終値 102 → 上ヒゲ 2、下ヒゲ 1、実体 2、値幅 5
    f = bar_shape(bar(100, 104, 99, 102), 1, 2.5)
    assert (f["wick_brk"], f["wick_opp"], f["body_r"]) == pytest.approx((0.4, 0.2, 0.4))
    assert f["size"] == pytest.approx(2.0) and f["against"] == 0
    # 売り：同じ足を売りのブレイクとして見ると、ブレイク方向は下ヒゲ。陽線なので向きは逆
    g = bar_shape(bar(100, 104, 99, 102), -1, 2.5)
    assert (g["wick_brk"], g["wick_opp"], g["against"]) == pytest.approx((0.2, 0.4, 1))
    # コマ足：実体がごく小さい
    k = bar_shape(bar(100, 102, 98, 100.2), 1, 1.0)
    assert k["body_r"] == pytest.approx(0.05) and k["wick_brk"] + k["wick_opp"] + k["body_r"] == pytest.approx(1.0)
    assert bar_shape(bar(100, 100, 100, 100), 1, 1.0) is None


def test_break_quality_score_rises_with_wick_relative_to_penetration_and_small_body():
    """RP-004 §4.8：ヒゲが抜け幅に比べて長いほど、実体が小さいほど、点数（続伸しない形の確率）が上がる。両方向で対称。"""
    from breakout.features import QUALITY_COEF, break_quality
    A = 10.0
    # 買い：AOIの価格 100、終値 105（抜け幅 0.5）、始値 99、高値 110（上ヒゲ 0.5 → 比 1.0）、安値 98
    q = break_quality(dict(o=99, h=110, l=98, c=105), 1, A, 100)
    assert abs(q["ratio"] - 1.0) < 1e-9 and abs(q["body_atr"] - 0.6) < 1e-9 and abs(q["pen_mid"] - 0.5) < 1e-9
    z = QUALITY_COEF["const"] + QUALITY_COEF["log_ratio"] * math.log(1.0) + QUALITY_COEF["log_body_atr"] * math.log(0.6)
    assert abs(q["score"] - 1 / (1 + math.exp(-z))) < 1e-12
    # 売り（上下を反転した同じ足）は同じ点数
    s = break_quality(dict(o=101, h=102, l=90, c=95), -1, A, 100)
    assert abs(s["score"] - q["score"]) < 1e-12
    # ヒゲが長いほど点数が上がる
    assert break_quality(dict(o=99, h=120, l=98, c=105), 1, A, 100)["score"] > q["score"]
    # 実体が小さいほど点数が上がる（ヒゲ・抜け幅は同じ）
    assert break_quality(dict(o=104, h=110, l=98, c=105), 1, A, 100)["score"] > q["score"]
    # 終値が AOIの価格を越えていなければ None
    assert break_quality(dict(o=99, h=110, l=98, c=99.5), 1, A, 100) is None
