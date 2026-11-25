"""手法 v1（1h の EQ 水準のブレイク → 下位足の執行）の検査。仕様：docs/algorithms/eq-break-method-v1.md。"""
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


K2 = dict(E.P_EQ, k=2)      # 下の短い形は、山の左右2本で作ってある（既定は3本。第1.3版）


def test_bar_that_only_passes_through_is_not_a_touch():
    """本人の指摘（2026-05-20 の日経）：ブレイクの直前に水準を通過しただけの足は高値ではない。
    水準に届いたあと、離れて終わる足（押し）が来て初めてタッチと数える。"""
    passing = _seq([97, 99.5, 97.5, 98.0, 99.3, 103.0])              # 2回目は届いただけで、押しがないまま抜けた
    ev, _ = E.detect(passing, K2)
    assert not [e for e in ev if e["b"] == len(passing) - 1]
    confirmed = _seq([97, 99.5, 97.5, 98.0, 99.3, 97.6, 98.6, 103.0])  # 2回目のあとに押しが入った
    ev, _ = E.detect(confirmed, K2)
    hit = [e for e in ev if e["b"] == len(confirmed) - 1]
    assert len(hit) == 1 and hit[0]["touches"] == 2
    assert confirmed[hit[0]["first"]]["c"] == 99.5                    # 線を引き始める足＝最初のタッチ


def test_body_held_touch_counts_even_if_wick_pierces():
    """Sōshi さん：ヒゲの大小はあっても、実体が一定の価格帯で止まっていればよい。"""
    bars = _seq([97, 99.5, 97.5, 98.0, 99.4, 97.6, 98.6, 103.0])
    bars[-4]["h"] = 100.9                                             # 2回目のタッチの足のヒゲだけが大きく越える
    ev, _ = E.detect(bars, K2)
    assert [e for e in ev if e["b"] == len(bars) - 1]


def test_old_level_without_a_recent_touch_is_not_used():
    """本人の考察：最後の反発から大きく離れ、戻ってきてそのまま抜ける水準は別の型。最後のタッチが新しいことを求める。"""
    bars = _seq([97, 99.5, 97.5, 98.0, 99.3, 97.6] + [97.5 - 0.02 * i for i in range(60)] + [103.0])
    ev, _ = E.detect(bars, K2)
    assert not [e for e in ev if e["b"] == len(bars) - 1]
    ev, _ = E.detect(bars, dict(K2, recent=100))
    assert [e for e in ev if e["b"] == len(bars) - 1]


def test_adjacent_bars_at_the_same_level_are_not_equal_highs():
    """本人の指摘（2026-05-20 の XAUUSD）：となり合う足がそろっているだけでは Equal High としない。1本はさんでそろうならよい。
    2回目の訪問の前に、水準に触れない足（高値が帯に届かない足）が要る。"""
    adjacent = _seq([97, 99.5, 99.4, 99.5, 97.6, 98.6, 103.0])        # 3本続けて同じ高さ。離れたあと、戻らずに抜けた
    ev, _ = E.detect(adjacent, K2)
    assert not [e for e in ev if e["b"] == len(adjacent) - 1]
    spaced = _seq([97, 99.5, 97.5, 98.0, 99.4, 97.6, 98.6, 103.0])    # 間に、水準に触れない足をはさんで2回
    ev, _ = E.detect(spaced, K2)
    assert [e["touches"] for e in ev if e["b"] == len(spaced) - 1] == [2]


def test_one_long_cluster_of_touches_counts_as_a_level():
    """本人が認めた形（2026-05-27 の XAUUSD 4427、2026-11-04 の日経 62750）：同じ高さで、足をまたいで何本も止められている。
    訪問が1回でも、タッチが3本以上で、最初と最後が4本以上離れていれば水準とする。"""
    cluster = _seq([97, 99.5, 99.0, 99.5, 99.1, 99.5, 97.6, 98.6, 103.0])
    ev, _ = E.detect(cluster, K2)
    hit = [e for e in ev if e["b"] == len(cluster) - 1]
    assert len(hit) == 1 and hit[0]["touches"] == 1 and hit[0]["nt"] >= 3


def _visits(rows, L=100.0, tol=0.5, dep=1.0):
    """rows：(高値, 終値) の並び。実体の上端は終値とする。"""
    H = np.array([r[0] for r in rows], float)
    C = np.array([r[1] for r in rows], float)
    return E.visits(H, C, C, 0, len(rows), L, tol, dep)


def test_wick_tip_inside_a_decline_is_not_a_reaction():
    """本人の指摘（2026-05-22 の EURUSD 1.16068）：1つ目の反応の足は高値を作っていない。下げの途中の1本のヒゲ先にすぎない。
    帯に触れたまま高値を切り下げて離れていく足だけの訪問は数えない（第1.4版）。"""
    rows = [(100.3, 98.5),      # 水準の高さから下げて終わる足（帯に触れている）
            (100.1, 97.0),      # その次の足：高値を切り下げ、ヒゲ先が帯に触れただけで、さらに下げる
            (97.5, 97.2),       # 空いた足
            (100.0, 99.6),      # 下から上がってきて帯に届く
            (98.0, 98.5)]       # 離れて終わる（1回目の訪問の確定）
    assert _visits(rows) == [(3, 3, 1, 1)]


def test_cluster_held_at_the_level_after_a_drop_still_counts():
    """本人が認めた形（2026-05-21 の XAUUSD 4529.8・4542.6、2026-11-02 の日経 62985）：下げてきた直後でも、
    何時間か同じ高さで止められ、その中で高値を作った足があれば訪問とする（横切りの規則〔第1.6版〕を使わない形。62985 は第1.6版では同じ足で検出しない）。"""
    rows = [(100.3, 98.5), (100.0, 99.7), (100.2, 99.6), (99.0, 98.5)]
    assert _visits(rows) == [(1, 2, 2, 2)]
    after_cross = [(98.8, 98.5), (100.0, 99.7), (99.9, 98.5)]      # 1本前の足が帯に触れていなければ、高値を切り下げても反応
    assert _visits(after_cross) == [(1, 2, 2, 2)]


def _visits_o(rows, L=100.0, tol=0.5, dep=1.0):
    """rows：(始値, 高値, 終値) の並び。実体の上端は max(始値, 終値)。横切りの規則（第1.6版）を使う。"""
    O = np.array([r[0] for r in rows], float)
    H = np.array([r[1] for r in rows], float)
    C = np.array([r[2] for r in rows], float)
    return E.visits(H, np.maximum(O, C), C, 0, len(rows), L, tol, dep, O)


def test_bar_right_after_a_cross_from_above_is_not_a_reaction():
    """本人の指摘（2026-06-09 16:00・2026-05-26 10:00 の EURUSD）：上から水準を割ってきた足の次の足は、
    下降の中のはらみ足・流れの中で止まっているだけで、高値ではない（第1.6版）。"""
    rows = [(100.8, 100.9, 98.8),   # 帯の上から割り込み、下で終える（横切ってきた足）
            (98.8, 100.1, 99.0),    # その流れの中で帯に触れた足（v1.5 はここを1回目の訪問にしていた）
            (99.0, 99.1, 98.0),     # 離れて終わる（空いた足）
            (98.0, 98.3, 98.1),     # 空いた足
            (98.1, 100.0, 99.6),    # 下から上がってきて帯に届く
            (99.4, 99.45, 98.5)]    # 離れて終わる
    assert _visits_o(rows) == [(4, 4, 1, 1)]
    H = np.array([r[1] for r in rows]); C = np.array([r[2] for r in rows])  # noqa: E702
    assert E.visits(H, np.maximum([r[0] for r in rows], C), C, 0, len(rows), 100.0, 0.5, 1.0) == [(1, 1, 1, 1), (4, 4, 1, 1)]   # 規則なし（v1.5）


def test_cap_after_a_drop_counts_once_price_rises_back():
    """本人が認めた形（2026-05-21 の XAUUSD 4542.6）：下げてきたあと、下で終えた足から高値を切り上げて戻り、
    何時間か同じ高さで止められた。横切ってきた動きは、ここで終わったとみる（第1.6版の (b)）。"""
    rows = [(101.5, 101.6, 98.5),   # 帯の上から割ってきて、下で終える
            (98.5, 99.6, 98.0),     # 帯に触れ（高値を切り下げ）、下で終える：まだ横切ってきた動きの中
            (98.0, 99.7, 99.6),     # 下で終えた足のあと、高値を切り上げて帯に戻る → ここから訪問
            (99.6, 99.7, 98.5),     # 離れて終わる（訪問の確定）
            (98.5, 98.9, 98.6),     # 空いた足
            (98.6, 100.2, 99.7),    # 2回目
            (99.4, 99.45, 98.4)]    # 離れて終わる
    assert _visits_o(rows) == [(2, 3, 2, 2), (5, 5, 1, 1)]


def test_ltf_structure_touched_only_before_the_retest_is_not_used():
    """本人の指摘（2026-05-22 の EURUSD 06:00 の確定）：確定のあと価格が 1h の水準まで戻った（再テスト）なら、
    それより前に触れられたきりの1分足の構造（ブレイク足の中でできた安値）ではなく、戻ったあとにできた構造で入る（第1.4版）。"""
    h = np.array([10.0, 11.0, 10.4, 10.3, 11.0, 10.5, 10.2, 10.6, 10.3, 10.6, 10.5])   # 端は 11.0（1・4）、棚は 10.6（7・9）
    st = lambda fresh: X.eq_structure(h, h - 0.2, h - 0.4, h - 0.2, 0, len(h), 2, 0.05, 0.3, 3, fresh=fresh)  # noqa: E731
    assert st(-1)[0] == 11.0                    # 再テストがなければ、レンジの端
    assert st(6)[0] == 10.6                     # 足 6 で再テスト：11.0 はそれより前に触れられたきり。そのあとにも高値がそろう 10.6


def test_break_bar_that_opens_beyond_the_level_is_flagged_as_gap():
    """本人の指摘（2026-05-24 の XAUUSD）：窓を開けてブレイクしたときは入らない。"""
    bars = _seq([97, 99.5, 97.5, 98.0, 99.4, 97.6, 98.6, 103.0])
    ev, _ = E.detect(bars, K2)
    assert [e["gap"] for e in ev if e["b"] == len(bars) - 1] == [False]
    bars[-1]["o"] = 101.5                                             # 週明けなどで、始値がもう水準の上にある
    ev, _ = E.detect(bars, K2)
    assert [e["gap"] for e in ev if e["b"] == len(bars) - 1] == [True]
    t, o, h, l, c = _scene()
    assert X.simulate(t, o, h, l, c, 1, dict(EV, gap=True), np.array([103.0]), 0.02, 1, P)["skip"] == "窓"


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


def _st(h, j=None, lo_off=0.4, c_off=0.2, sep=2, bw=0.05, depth=0.3, form=15):
    h = np.array(h, float)
    return X.eq_structure(h, h - c_off, h - lo_off, h - c_off, 0, len(h) if j is None else j, sep, bw, depth, form)


def test_structure_needs_a_second_touch_after_a_pullback():
    t, o, h, l, c = _scene()
    bt = np.maximum(o, c)
    assert X.eq_structure(h, bt, l, c, 0, 64, 2, 0.05, 0.3, 15) is None      # 101.0 に届いた足（61）のあと、まだ戻ってきていない
    lvl, b1, org = X.eq_structure(h, bt, l, c, 0, 68, 2, 0.05, 0.3, 15)
    assert lvl == 101.0 and b1 == 61 and org == 61                            # 2回目（65）の前の押しの起点は、1回目のタッチ


def test_structure_is_the_range_edge_not_a_small_shelf_inside_the_range():
    """本人の指摘（2026-05-25・27・28 の XAUUSD）：機械が捉えた1分足の線は小さすぎる。構えるべきはレンジの端。
    終値で上に抜かれてから間もない水準（レンジの途中の棚）は使わない。"""
    h = [10.0, 11.0, 10.4, 10.3, 11.0, 10.5, 10.2, 10.6, 10.3, 10.6, 10.5]   # 端は 11.0（1・4）。10.6（7・9）は途中の棚
    assert _st(h)[0] == 11.0
    shelf = [11.3, 11.3] + h[5:]                                              # 終値で 10.6 の上にいた足のあとの、棚だけ
    assert _st(shelf, form=15) is None                                        # 抜かれてから間もない棚は使わない
    assert _st(shelf, form=3)[0] == 10.6                                      # 十分に時間がたっていれば使う


def test_structure_is_not_drawn_at_a_lone_spike():
    """本人の指摘（2026-05-21 の XAUUSD）：1本だけ飛び出たヒゲの先ではなく、たくさんの足が反応している高さに引く。"""
    h = [10.0, 11.0, 10.4, 11.0, 10.5, 11.3, 10.4, 10.98, 10.6]             # 11.3 は1本だけ。11.0 に3回
    c = np.array(h) - 0.2
    c[5] = 10.9                                                               # 飛び出た足も、終値は 11.0 の下
    lvl, b1, org = X.eq_structure(np.array(h), c, np.array(h) - 0.4, c, 0, 9, 2, 0.05, 0.3, 15)
    assert lvl == 11.0 and b1 == 1


def test_structure_accepts_quick_touches_at_a_fresh_extreme():
    """本人の日経の事例（2026-11-13 09:55〜10:01）の形：新しい端で、1〜2分おきに同じ高さへ届く。"""
    h = [10, 10.3, 11.0, 10.6, 11.0, 10.6, 11.0, 10.8]
    lvl, b1, org = _st(h, lo_off=0.5)
    assert lvl == 11.0 and b1 == 2


def test_structure_rejects_staircase_and_flat_shelf():
    assert _st([10, 10.2, 10.4, 10.6, 10.62, 10.64, 10.66], lo_off=0.05, c_off=0.02) is None   # 上げ続ける途中で高値が並んだだけ
    assert _st([10, 10.2, 10.5, 11.0, 10.98, 10.99, 10.9], lo_off=0.1, c_off=0.05) is None     # 高値は並ぶが、押しがない


def test_sl_origin_is_the_last_pullback_before_the_final_touches():
    """SL は直近の押し安値の外。最後のタッチのまとまりの前の押しから数える。"""
    h = np.array([10.0, 11.0, 10.3, 10.2, 11.0, 10.6, 10.4, 10.98, 11.0, 10.9])
    lvl, b1, org = X.eq_structure(h, h - 0.2, h - 0.4, h - 0.2, 0, 10, 2, 0.05, 0.3, 15)
    assert (lvl, b1, org) == (11.0, 1, 4)                                     # 最後のまとまり（7・8）の前のタッチは 4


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


def test_pivot_at_the_height_of_the_broken_ltf_structure_is_not_a_tp_cap():
    """本人の判断（EURUSD 05-24 18:00）：入値のすぐ上にある 1h の山が、抜けた1分足の構造と同じ高さ（線＋帯の幅以内）なら、
    いま抜けている帯の一部で、TP の上限にしない（第1.7版）。帯より先の山は、これまでどおり上限にする（XAUUSD 05-27 21:00 の「左のヒゲで RR 不足」）。"""
    t, o, h, l, c = _scene(trigger_close=101.1)                 # 構造の線 101.0、帯の幅 max(0.02, 0.10×2.0)＝0.2、入値 101.12
    lv = np.array([101.15, 103.0])
    r = X.simulate(t, o, h, l, c, 1, EV, lv, 0.02, 1, P)
    assert r["skip"] == "" and abs(r["tp"] - 102.98) < 1e-9
    assert X.simulate(t, o, h, l, c, 1, EV, lv, 0.02, 1, dict(P, tp_near_struct=False))["skip"] == "RR不足"
    far = np.array([101.4, 103.0])                             # 帯（101.2）より先の山は上限のまま
    assert X.simulate(t, o, h, l, c, 1, EV, far, 0.02, 1, P)["skip"] == "RR不足"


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


def test_levels_eq_keeps_broken_lines_until_price_closes_through_them():
    """本人の指摘（2026-05-25 の XAUUSD）：TP は、機械も引いている 1h の線（上に抜けたあと、下から支える線）。"""
    c1 = np.array([10, 12, 13, 14, 13, 12.5, 12.2], float)
    ev = [dict(b=1, L=11.0), dict(b=2, L=12.4), dict(b=0, L=9.0)]
    assert list(X.levels_eq(ev, c1, 6, -1, 100)) == [-11.0, -9.0]    # 売り：12.4 は、そのあと終値で下に抜けた。11.0 と 9.0 は残る
    assert list(X.levels_eq(ev, c1, 6, 1, 100)) == []                # 買い：どの線も、そのあと終値が上にある
    assert list(X.levels_eq(ev, c1, 6, -1, 5)) == [-11.0]            # さかのぼる本数の外（b=0）は使わない


def test_ltf_files_are_joined_and_newer_file_wins(tmp_path, monkeypatch):
    """1分足は、期間で分けたファイル（<銘柄>_2015-2024）と 2025年以降のファイルをつなげて読む。同じ時刻は新しいファイルを残す。"""
    import gzip
    import json
    from breakout import data as D
    d = tmp_path / "data/ohlcv-1m-dukascopy"
    d.mkdir(parents=True)
    old = dict(t=[60, 120, 180], o=[1, 2, 3], h=[1, 2, 3], l=[1, 2, 3], c=[1, 2, 3])
    new = dict(t=[180, 240], o=[9, 4], h=[9, 4], l=[9, 4], c=[9, 4])
    for name, b in (("ZZZ_2015-2024.json.gz", old), ("ZZZ.json.gz", new)):
        with gzip.open(d / name, "wt") as f:
            json.dump({"bars": b}, f)
    monkeypatch.setattr(D, "ROOT", tmp_path)
    m = D.load_ltf_columns("ZZZ")
    assert list(m["t"]) == [60, 120, 180, 240] and list(m["c"]) == [1, 2, 9, 4]
