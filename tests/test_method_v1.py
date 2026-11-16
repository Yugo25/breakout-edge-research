"""手法 v1（1h の EQ 水準のブレイク → 下位足の執行）の検査。仕様：docs/method/1h-eq-break-method.md。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout import eqlevel as E  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from breakout.data import load_bars  # noqa: E402

T0 = 1_600_000_000 - 1_600_000_000 % 3600


def _bars(closes, wick=0.2):
    out, prev = [], closes[0]
    for i, c in enumerate(closes):
        out.append(dict(t=T0 + 3600 * i, o=prev, h=max(prev, c) + wick, l=min(prev, c) - wick, c=c, v=0))
        prev = c
    return out


def _shape(dip=3.0, last=103.0):
    """横ばい → 高値 100 付近に2回タッチ（間に dip の押し）→ last で確定。"""
    base = [95 + (i % 2) * 0.5 for i in range(190)]
    return _bars(base + [97, 99.5, 97.5, 99.5 - dip, 97.5, 99.5, 98, 98.5, last])


def test_eq_break_detected_with_two_touches_and_pullback():
    bars = _shape()
    ev, _ = E.detect(bars)
    hit = [e for e in ev if e["b"] == len(bars) - 1 and e["dir"] == "long"]
    assert len(hit) == 1 and hit[0]["touches"] >= 2 and abs(hit[0]["L"] - 99.6) < 0.3


def test_no_event_without_body_close_beyond_level():
    bars = _shape(last=99.0)          # 終値が水準を越えない
    ev, _ = E.detect(bars)
    assert not [e for e in ev if e["b"] == len(bars) - 1]


def test_short_side_is_mirror_of_long_side():
    bars = _shape()
    ev, _ = E.detect(E.mirror(bars))
    hit = [e for e in ev if e["b"] == len(bars) - 1 and e["dir"] == "short"]
    assert len(hit) == 1 and abs(hit[0]["L"] + 99.6) < 0.3


def _seq(tail):
    return _bars([95 + (i % 2) * 0.5 for i in range(190)] + tail)


def test_bar_that_only_passes_through_is_not_a_touch():
    """本人の指摘（2026-05-20 の日経）：ブレイクの直前に水準を通過しただけの足は高値ではない。
    水準に届いたあと、離れて終わる足（押し）が来て初めてタッチと数える。"""
    passing = _seq([97, 99.5, 97.5, 98.0, 99.3, 103.0])              # 2回目は届いただけで、押しがないまま抜けた
    ev, _ = E.detect(passing)
    assert not [e for e in ev if e["b"] == len(passing) - 1]
    confirmed = _seq([97, 99.5, 97.5, 98.0, 99.3, 97.6, 98.6, 103.0])  # 2回目のあとに押しが入った
    ev, _ = E.detect(confirmed)
    hit = [e for e in ev if e["b"] == len(confirmed) - 1]
    assert len(hit) == 1 and hit[0]["touches"] == 2
    assert confirmed[hit[0]["first"]]["c"] == 99.5 and confirmed[hit[0]["last"]]["c"] == 99.3   # 線を引き始める足＝最初のタッチ


def test_body_held_touch_counts_even_if_wick_pierces():
    """Sōshi さん：ヒゲの大小はあっても、実体が一定の価格帯で止まっていればよい。"""
    bars = _seq([97, 99.5, 97.5, 98.0, 99.4, 97.6, 98.6, 103.0])
    bars[-4]["h"] = 100.9                                             # 2回目のタッチの足のヒゲだけが大きく越える
    ev, _ = E.detect(bars)
    assert [e for e in ev if e["b"] == len(bars) - 1]


def test_old_level_without_a_recent_touch_is_not_used():
    """本人の考察：最後の反発から大きく離れ、戻ってきてそのまま抜ける水準は別の型。最後のタッチが新しいことを求める。"""
    bars = _seq([97, 99.5, 97.5, 98.0, 99.3, 97.6] + [97.5 - 0.05 * i for i in range(30)] + [103.0])
    ev, _ = E.detect(bars)
    assert not [e for e in ev if e["b"] == len(bars) - 1]
    ev, _ = E.detect(bars, dict(E.P_EQ, recent=100))
    assert [e for e in ev if e["b"] == len(bars) - 1]


def test_detection_uses_no_future_bars():
    bars = load_bars()[:3000]
    full, _ = E.detect(bars)
    cut, _ = E.detect(bars[:2500])
    key = lambda ev: [(e["b"], e["dir"], round(e["L"], 6)) for e in ev if e["b"] < 2500]  # noqa: E731
    assert key(full) == key(cut) and len(key(cut)) > 20


def _ltf(highs_lows_closes):
    t = np.array([T0 + 3600 + 60 * i for i in range(-60, len(highs_lows_closes) - 60)], float)
    h = np.array([x[0] for x in highs_lows_closes], float)
    l = np.array([x[1] for x in highs_lows_closes], float)
    c = np.array([x[2] for x in highs_lows_closes], float)
    o = np.concatenate([[c[0]], c[:-1]])
    return t, o, h, l, c


def _scene(trigger_close=101.3, after=None):
    """確定前の60分は 1h の水準（100）より下の 99.5 付近。確定後、1分足で 101.0 に2回タッチしてから終値で抜ける。"""
    pre = [(99.6, 99.4, 99.5)] * 60
    post = [(100.6, 100.3, 100.5), (101.0, 100.5, 100.8), (100.8, 100.5, 100.6), (100.7, 100.4, 100.5), (100.8, 100.5, 100.7),
            (101.0, 100.6, 100.8), (100.9, 100.6, 100.7), (100.8, 100.55, 100.7), (trigger_close + 0.05, 100.7, trigger_close)]
    post += after if after is not None else [(101.5 + 0.2 * i, 101.2 + 0.2 * i, 101.4 + 0.2 * i) for i in range(40)]
    return _ltf(pre + post)


EV = dict(tb=T0, L=100.0, A=2.0, Lb=99.0)
P = dict(X.P_EXEC, ny_block=None, sl_origin="structure")


def test_equal_highs_needs_a_swing_and_a_second_touch():
    t, o, h, l, c = _scene()
    assert X.equal_highs(h, l, c, 0, 64, 2, 2, 0.05, 0.3) is None      # 山（61）に、もう一度届いた足がまだない
    lvl, b1, b2 = X.equal_highs(h, l, c, 0, 68, 2, 2, 0.05, 0.3)
    assert lvl == 101.0 and (b1, b2) == (61, 65)


def test_equal_highs_accepts_swing_plus_touch_two_bars_later():
    """本人の日経の事例（2026-05-21 20:01〜20:04）の形：山の2分後の足が同じ高さで止められる。"""
    h = np.array([10, 10.2, 10.5, 11.0, 10.9, 10.98, 10.7])
    lvl, b1, b2 = X.equal_highs(h, h - 0.4, h - 0.2, 0, 7, 2, 2, 0.05, 0.3)
    assert lvl == 11.0 and (b1, b2) == (3, 5)


def test_equal_highs_accepts_three_touches_without_a_swing():
    """本人の日経の事例（2026-11-13 09:57〜10:01）の形：いちばん高い足は別にあり、その下で同じ高さに3回届く。"""
    h = np.array([10, 10.3, 11.5, 10.6, 11.0, 10.6, 11.0, 11.01, 10.8])
    lvl, b1, b2 = X.equal_highs(h, h - 0.5, h - 0.2, 0, 9, 2, 2, 0.05, 0.3)
    assert lvl == 11.01 and (b1, b2) == (4, 7)


def test_equal_highs_rejects_staircase_and_flat_shelf():
    up = np.array([10, 10.2, 10.4, 10.6, 10.62, 10.64, 10.66])       # 上げ続ける途中で高値が並んだだけ
    assert X.equal_highs(up, up - 0.05, up - 0.02, 0, 7, 2, 2, 0.05, 0.3) is None
    h = np.array([10, 10.2, 10.5, 11.0, 10.98, 10.99, 10.9])         # 山と次の足が並ぶが、押しがない
    assert X.equal_highs(h, h - 0.1, h - 0.05, 0, 7, 2, 2, 0.05, 0.3) is None


def test_leg_origin_is_last_swing_low_before_structure():
    lo = np.array([10.5, 10.2, 10.0, 10.3, 10.6, 10.8, 10.7, 10.75, 10.9])
    assert X.leg_origin(lo, 5, 8, 2, 0) == 2                          # 構造の1つ目の足（5）より前の谷
    t, o, h, l, c = _scene()
    r = X.simulate(t, o, h, l, c, 1, EV, np.array([110.0]), 0.02, 1, dict(P, sl_origin="leg"))
    assert r["sl_type"] == "起点" and abs(r["sl"] - (99.4 - 0.02)) < 1e-9   # 確定前の谷（99.4）までさかのぼる


def test_trade_enters_on_close_beyond_equal_highs_and_hits_tp():
    t, o, h, l, c = _scene()
    r = X.simulate(t, o, h, l, c, 1, EV, np.array([103.0]), 0.02, 1, P)
    assert r["skip"] == "" and r["wait"] == 9 and r["sl_type"] == "起点"
    assert abs(r["entry"] - 101.32) < 1e-9 and abs(r["sl"] - (100.4 - 0.02)) < 1e-9 and abs(r["tp"] - 102.98) < 1e-9
    assert r["res"] == "TP" and abs(r["net"] - r["rr"]) < 1e-9


def test_skip_when_nearest_level_gives_too_little_reward():
    t, o, h, l, c = _scene()
    r = X.simulate(t, o, h, l, c, 1, EV, np.array([101.6, 103.0]), 0.02, 1, P)
    assert r["skip"] == "RR不足"
    r2 = X.simulate(t, o, h, l, c, 1, EV, np.array([101.6, 103.0]), 0.02, 1, dict(P, tp_mode="next"))
    assert r2["skip"] == "" and r2["tp_type"] == "先"


def test_sl_moves_outside_level_when_origin_is_too_close():
    t, o, h, l, c = _scene()
    r = X.simulate(t, o, h, l, c, 1, EV, np.array([110.0]), 0.02, 1, dict(P, rmin_a=0.6))
    assert r["sl_type"] == "水準の外" and abs(r["sl"] - (99.4 - 0.02)) < 1e-9   # 水準と、ブレイク足の高値以降の安値の、低いほうの外


def test_breakeven_after_reaching_be_threshold():
    after = [(102.1, 101.2, 101.9), (101.9, 101.0, 101.1)] + [(101.2, 101.0, 101.1)] * 30
    t, o, h, l, c = _scene(after=after)
    r = X.simulate(t, o, h, l, c, 1, EV, np.array([110.0]), 0.02, 1, P)
    assert r["res"] == "BE" and abs(r["net"]) < 1e-9


def test_timeout_negation_and_session_block():
    t, o, h, l, c = _scene(trigger_close=100.9, after=[(100.95, 100.6, 100.8)] * 60)
    assert X.simulate(t, o, h, l, c, 1, EV, np.array([103.0]), 0.02, 1, P)["skip"] == "タイムアウト"
    t, o, h, l, c = _scene()
    assert X.simulate(t, o, h, l, c, 1, dict(EV, Lb=100.45), np.array([103.0]), 0.02, 1, P)["skip"] == "否定"
    hr = X.ny_hour(T0 + 3600)
    assert X.simulate(t, o, h, l, c, 1, EV, np.array([103.0]), 0.02, 1, dict(P, ny_block=(hr, hr + 1)))["skip"] == "時間帯"


def test_levels_1h_drops_levels_already_closed_above():
    H = np.array([1, 2, 3, 9, 3, 2, 1, 2, 5, 2, 1, 1, 1, 6.0])
    C = np.array([1, 2, 3, 4, 3, 2, 1, 2, 4, 2, 1, 1, 1, 6.0])
    lv = X.levels_1h(H, C, C, 13, 2, 100)
    assert list(lv) == [9.0]                                        # 5 と 4 は終値 6 で越えられている
