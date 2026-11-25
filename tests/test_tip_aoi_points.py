"""第8.3版の候補「独立した反応点」（tip_aoi.Long.points・points_ok）の検査。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/06-aoi-v8-detection/pipeline"))
import tip_aoi as T  # noqa: E402

L, A = 100.0, 1.0


def make(lows, rebounds, **kw):
    p = dict(indep_x=1.0, far_f=3.0, far_rule="need3", approach_k=5, min_points=2)
    p.update(kw)
    obj = T.Long.__new__(T.Long)            # 足と設定だけを持たせる（ATR や揺れの計算は使わない）
    obj.bars, obj.p = [{"l": x} for x in lows], p
    s = {"L": L, "rebounds": rebounds}
    pts, after = obj.points(s, len(lows) - 1, A)
    ok = obj.points_ok(s, len(lows) - 1, A)
    return len(pts), after, ok


def test_close_rebounds_merge_into_one_point():
    # 反発の間の離れが 0.6×ATR だけ → 1点、事象にしない
    lows = [99.9, 99.4, 99.9, 99.5, 99.8, 99.9]
    assert make(lows, [[0], [2]])[::2] == (1, False)


def test_separated_rebounds_are_independent():
    lows = [99.9, 98.5, 99.9, 99.2, 99.8, 99.9]
    n, after, ok = make(lows, [[0], [2]])
    assert n == 2 and ok and abs(after - 0.8) < 1e-9


def test_far_return_needs_three_points():
    # 2点のあと 4×ATR 離れて戻り、そのまま抜ける → 事象にしない
    lows = [99.9, 98.5, 99.9, 97.0, 96.0, 97.5, 98.5, 99.5, 99.9]
    assert make(lows, [[0], [2]]) == (2, 4.0, False)
    # 3点あれば事象にする
    lows3 = [99.9, 98.5, 99.9, 98.5, 99.9, 97.0, 96.0, 98.0, 99.9]
    assert make(lows3, [[0], [2], [4]])[::2] == (3, True)
    # forbid なら3点でも事象にしない
    assert make(lows3, [[0], [2], [4]], far_rule="forbid")[2] is False


def test_approach_after_far_departure_is_not_a_point():
    # 2点 → 4×ATR 離れる → ブレイクの2本前に線に触れる：寄り付きとして数えず、最後の点のあとの離れは 4
    lows = [99.9, 98.5, 99.9, 97.0, 96.0, 98.0, 99.9, 99.5, 99.9]
    n, after, ok = make(lows, [[0], [2], [6]])
    assert n == 2 and after == 4.0 and not ok


def make_t(rebounds, b, **kw):
    """時間で測る版（第8.3版の候補）。rebounds は反発ごとの足の番号。"""
    p = dict(T.PARAMS_V83)
    p.update(kw)
    obj = T.Long.__new__(T.Long)
    obj.bars, obj.p = [{"l": 0.0}] * (b + 1), p
    s = {"L": 1.0, "rebounds": rebounds}
    pts, blank = obj.points(s, b, 1.0)
    return len(pts), blank, obj.points_ok(s, b, 1.0)


def test_time_adjacent_rebounds_are_one_point():
    # 続けて出た反発（次の足）は同じ点 → 1点で事象にしない
    assert make_t([[10, 11], [12]], 16) == (1, 4, False)


def test_time_two_bars_apart_are_independent():
    # 2本あとの反発は別の点。反応していた期間 5本、空白 3本 < max(6, 1.5×5)
    assert make_t([[10], [12, 14]], 17) == (2, 3, True)
    # 空白の下限：点が短くても、6本未満の空白は空白とみなさない
    assert make_t([[10], [12]], 16)[2] is True


def test_time_long_blank_is_return_and_break():
    # 期間 7本（10〜16）のあと、空白 12本 ≥ max(6, 1.5×7) → 久しぶりに戻って抜けた形
    assert make_t([[10], [14, 16]], 28) == (2, 12, False)


def test_time_touch_right_before_break_after_blank_is_not_a_point():
    # 期間 5本のあと 20本の空白、ブレイク足の2本前に触れただけ → 寄り付きとして数えない
    n, blank, ok = make_t([[10], [12, 14], [34]], 36)
    assert n == 2 and blank == 22 and not ok
    # 空白のあと4本前に反応した（寄り付きでない）なら点に数え、空白はその点から測る
    n, blank, ok = make_t([[10], [12, 14], [34]], 38)
    assert n == 3 and blank == 4 and ok          # 期間 25本（10〜34）、空白 4本 < 1.5×25
