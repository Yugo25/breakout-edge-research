"""v85.py（第8.5版の候補：先の水準・形の型・反発の質）の検査。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
import v85  # noqa: E402


def bar(h, l, c=None):
    c = (h + l) / 2 if c is None else c
    return dict(o=c, h=h, l=l, c=c)


def test_pivots_and_room():
    hs = [10, 11, 12, 15, 12, 11, 10, 11, 12, 13.1, 12, 11, 10, 10, 10, 10]
    bars = [bar(h, h - 1) for h in hs] + [bar(12.6, 11.5, 12.5)]          # 最後がブレイク足（終値 12.5）
    b = len(bars) - 1
    assert v85.pivots(bars, 0, b, 3) == [15, 9, 13.1, 9]                    # 山 15・13.1、谷 9（足6）・9（足12：横ばいの最初の足）
    r = v85.room(bars, b, 1.0, dict(v85.P85, look=100))
    assert r["room_any"] == pytest.approx(0.6) and r["level_any"] == 13.1  # 終値の上でいちばん近い水準
    assert r["room_strong"] == 10.0                                         # 集まった水準はない
    r = v85.room(bars, b, 10.0, dict(v85.P85, look=100))                    # ATR が大きければ 13.1 と 15 が同じ集まり
    assert r["level_strong"] == 13.1


def test_room_ignores_unconfirmed_pivot():
    hs = [10, 10, 10, 10, 10, 10, 14, 13, 12]                               # 山 14 のあと2本しかない → まだ確定していない
    bars = [bar(h, h - 1) for h in hs] + [bar(12, 11, 11.5)]
    assert v85.room(bars, len(bars) - 1, 1.0, dict(v85.P85, look=100))["level_any"] is None


def test_form_box_and_away():
    L, A = 100.0, 1.0
    # 箱：反発が等間隔で、線から 1.5ATR までしか離れない
    bars = [bar(100, 98.5) for _ in range(30)]
    f = v85.form(bars, 30, L, A, [[2], [10], [18], [26]], 2)
    assert f["form"] == "box" and f["late_reb"] in (0, 1, 2, 3) and f["reb_depth"] == pytest.approx(1.5)
    # 離れて戻った：反発 2・4 のあと 5ATR 離れ、26 で戻ってブレイク
    bars = [bar(100, 99) for _ in range(5)] + [bar(97, 95) for _ in range(20)] + [bar(100, 99) for _ in range(5)]
    f = v85.form(bars, 30, L, A, [[2], [4], [26]], 2)
    assert f["form"] == "away" and f["gap_frac"] == pytest.approx(22 / 28) and f["gap_dep"] == pytest.approx(5.0)
    assert f["early_span"] == 3 and f["late_reb"] == 1
    # 同じ空白でも、離れた幅が AWAY_DEP 未満なら箱
    bars = [bar(100, 99) for _ in range(5)] + [bar(99.5, 98.5) for _ in range(20)] + [bar(100, 99) for _ in range(5)]
    assert v85.form(bars, 30, L, A, [[2], [4], [26]], 2)["form"] == "box"
