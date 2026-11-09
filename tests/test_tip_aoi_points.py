"""第8.3版の候補「独立した反応点」（tip_aoi.Long.points・points_ok）の検査。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipelines/aoi_v8"))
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
