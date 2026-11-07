"""AOI検出（src/breakout/aoi.py）の規則ごとの検査。

値動きを手で作った小さなデータで、仕様（docs/algorithms/aoi-detection.md）の各規則が意図どおりに
働くかを確かめる。実行: python3 -m pytest tests/
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout.aoi import PARAMS, PARAMS_V6, PARAMS_V7, VERSION, close_line, detect, find_reactions  # noqa: E402
from breakout.data import atr_series  # noqa: E402

AOI = 110.0      # 作るAOIの価格（抵抗）


def mk(o, c, h=None, l=None):
    return dict(t=0, o=o, c=c, h=max(o, c) + 0.3 if h is None else h, l=min(o, c) - 0.3 if l is None else l, v=0)


class Chart:
    """終値を順に並べて足を作る。始値は前の足の終値。"""

    def __init__(self, start=100.0):
        self.bars, self.c = [], start

    def to(self, c, h=None, l=None, o=None):
        self.bars.append(mk(self.c if o is None else o, c, h, l))
        self.c = c
        return len(self.bars) - 1

    def walk(self, target, step=0.8):
        while abs(target - self.c) > 1e-9:
            self.to(self.c + max(-step, min(step, target - self.c)))

    def flat(self, n, lo, hi):
        for k in range(n):
            self.to(hi if k % 2 == 0 else lo)


def reaction(ch, high, back_to=107.5):
    """高値 high をつけて、back_to まで下がる（θ×ATR 以上の下げ = 反応）。高値の足を返す。"""
    ch.walk(high - 0.4)
    i = ch.to(high - 0.3, h=high)
    ch.walk(back_to)
    return i


def base(pre=30):
    ch = Chart()
    ch.flat(pre, 100.0, 100.4)
    return ch


def events_at(bars, b):
    atr = atr_series(bars, 14)
    return detect(bars, atr, find_reactions(bars, atr), PARAMS, b_range=[b])


def scenario(extra_before_break=None, gap_bars=8):
    """反応2回（110.0 と 109.8）のあと、終値 111 で上抜ける。"""
    ch = base()
    r1 = reaction(ch, AOI)
    ch.flat(gap_bars, 107.5, 107.9)
    r2 = reaction(ch, AOI - 0.2)
    ch.flat(6, 107.5, 107.9)
    if extra_before_break:
        extra_before_break(ch)
    ch.walk(109.4)
    b = ch.to(111.0)
    return ch.bars, b, (r1, r2)


def test_basic_break_is_detected():
    bars, b, (r1, r2) = scenario()
    ev = events_at(bars, b)
    assert len(ev) == 1
    e = ev[0]
    assert e["dir"] == "long" and e["n_react"] == 2 and e["zone_top"] == AOI
    assert [r["bar"] for r in e["reactions"]] == [r1, r2]
    assert e["formation"] == b - r1


def test_no_event_without_break():
    """終値が上端 + ext×ATR を越えなければブレイクではない。"""
    ch = base()
    reaction(ch, AOI)
    ch.flat(8, 107.5, 107.9)
    reaction(ch, AOI - 0.2)
    ch.flat(6, 107.5, 107.9)
    ch.walk(109.4)
    b = ch.to(AOI + 0.02)
    assert events_at(ch.bars, b) == []


def test_wick_overshoot_counts_as_reaction():
    """ヒゲが上端を越えても、実体が上端 + ext×ATR 以内なら反応に数える（第3版）。"""
    def overshoot(ch):
        ch.walk(109.5)
        ch.to(109.9, h=AOI + 0.5)        # 高値 110.5（ヒゲで越える）、実体の上端 109.9（上端の内側）
        ch.walk(107.5)
        ch.flat(6, 107.5, 107.9)
    bars, b, _ = scenario(overshoot)
    ev = events_at(bars, b)
    assert len(ev) == 1 and ev[0]["n_react"] == 3 and ev[0]["n_overshoot"] == 1


def test_overshoot_alone_does_not_make_an_aoi():
    """AOIそのものは、上端・下端の内側の2回以上の反応で成り立つこと（第3版）。"""
    ch = base()
    reaction(ch, AOI)
    ch.flat(8, 107.5, 107.9)
    ch.walk(109.5)
    ch.to(109.9, h=AOI + 0.6)            # ヒゲの反応（実体は内側）。内側の反応は1回だけ
    ch.walk(107.5)
    ch.flat(6, 107.5, 107.9)
    ch.walk(109.4)
    b = ch.to(112.0)
    ev = events_at(ch.bars, b)
    assert all(e["zone_top"] != AOI for e in ev)
    # 同じ場面でヒゲの反応を内側の反応に置き換えれば、AOIになる（検査が空振りしていないことの確認）
    bars2, b2, _ = scenario()
    assert events_at(bars2, b2)[0]["zone_top"] == AOI


def test_body_break_resets_the_aoi():
    """反応の間に実体でAOIを越えた足があれば、それより前の反応は数えない（第4版・第6版）。"""
    ch = base()
    reaction(ch, AOI)
    ch.walk(109.6)
    ch.to(110.6)                          # 終値で上端を越える（実体でのブレイク）
    ch.walk(107.5)
    ch.flat(8, 107.5, 107.9)
    reaction(ch, AOI - 0.2)               # リセット後の反応は1回だけ
    ch.flat(6, 107.5, 107.9)
    ch.walk(109.4)
    b = ch.to(111.0)
    assert events_at(ch.bars, b) == []


def test_formation_longer_than_50_bars_is_out_of_scope():
    """リセット後の最初の反応が50本より前なら対象外（第5版）。"""
    bars, b, (r1, _) = scenario(gap_bars=60)
    assert b - r1 > PARAMS["form_max"]
    assert events_at(bars, b) == []


def test_reaction_just_before_break_is_counted():
    """右側の確定を待たず、θ×ATR 下がった時点で反応とする（第3版）。ブレイク直前の反応も数える。"""
    ch = base()
    r1 = reaction(ch, AOI)
    ch.flat(8, 107.5, 107.9)
    r2 = reaction(ch, AOI - 0.2)
    ch.flat(4, 107.5, 107.9)
    ch.walk(109.6)
    r3 = ch.to(109.7, h=AOI - 0.1)        # 3本目の反応：直後に一気に下げる
    ch.to(108.2, h=109.75, l=108.0)
    ch.walk(109.4)
    b = ch.to(111.0)
    assert b - r3 <= 4
    ev = events_at(ch.bars, b)
    assert len(ev) == 1 and [r["bar"] for r in ev[0]["reactions"]] == [r1, r2, r3]


def test_no_lookahead_on_synthetic_chart():
    """ブレイク足までで切ったデータでも、同じ事象になる。"""
    bars, b, _ = scenario()
    ch_more = bars + [mk(111.0, 115.0), mk(115.0, 104.0)]
    assert events_at(bars, b) == events_at(ch_more, b)



def test_deeper_break_threshold_waits_for_a_deeper_close():
    """RP-003：抜け幅の下限 brk を大きくすると、浅い抜けはブレイクにならず、AOIは生きたまま、後の深い抜けがブレイクになる。"""
    def run(p):
        ch = base()
        reaction(ch, AOI)
        ch.flat(8, 107.5, 107.9)
        reaction(ch, AOI - 0.2)
        ch.flat(6, 107.5, 107.9)
        ch.walk(109.4)
        shallow = ch.to(AOI + 0.2)            # 上端を 0.2 だけ越えて引ける
        deep = ch.to(AOI + 1.5)               # 次の足で深く抜ける
        atr = atr_series(ch.bars, 14)
        evs = detect(ch.bars, atr, find_reactions(ch.bars, atr), p)
        return [e["b"] for e in evs if e["dir"] == "long"], shallow, deep, atr
    b6, shallow, deep, atr = run(PARAMS_V6)
    assert shallow in b6 and deep not in b6               # 第6版：浅い抜けでブレイクし、AOIはそこで終わる
    k = 0.85 / atr[shallow - 1]                           # 浅い抜け（0.2）と深い抜け（1.5）の間
    strict, _, _, _ = run(dict(PARAMS_V6, brk=k))
    assert shallow not in strict and deep in strict       # 厳しい基準：浅い抜けは見送り、深い抜けでブレイク
    same, _, _, _ = run(dict(PARAMS_V6, brk=PARAMS_V6["ext"]))
    assert same == b6                                     # brk = ext なら第6版と同じ


def test_close_line_takes_the_farther_of_edge_and_price_lines():
    """RP-003 §5b：ブレイクの終値の線は「端 + brk×ATR」と「AOIの価格 + brk_price×ATR」の遠いほう（両方向）。"""
    p = dict(PARAMS_V6, brk=0.0, brk_price=0.32)
    A = 10.0
    # 買い：端 110、価格 108 → 価格の線 111.2 が端より外 → 111.2
    assert abs(close_line(110.0, 1, A, p, 108.0) - 111.2) < 1e-9
    # 買い：端 110、価格 109.9 → 価格の線 113.1
    assert abs(close_line(110.0, 1, A, p, 109.9) - 113.1) < 1e-9
    # 売り：端 100、価格 103 → 価格の線 99.8
    assert abs(close_line(100.0, -1, A, p, 103.0) - 99.8) < 1e-9
    # 売り：端 100、価格 100.1 → 価格の線 96.9
    assert abs(close_line(100.0, -1, A, p, 100.1) - 96.9) < 1e-9
    # 帯が広く、価格の線が端より内側なら端の線（brk=0 → 端そのもの）
    assert abs(close_line(110.0, 1, A, p, 105.0) - 110.0) < 1e-9
    # brk_price を使わない（第6版）なら価格は無視
    assert abs(close_line(110.0, 1, A, PARAMS_V6, 105.0) - (110.0 + PARAMS_V6["ext"] * A)) < 1e-9


def test_price_referenced_break_waits_until_far_enough_from_the_aoi_price():
    """RP-003 §5b：AOIの価格から brk_price×ATR 以上抜けるまではブレイクにせず、AOIは生きたまま。"""
    def run(p):
        ch = base()
        reaction(ch, AOI)
        ch.flat(8, 107.5, 107.9)
        reaction(ch, AOI - 0.2)               # 価格（中央値）は 109.9
        ch.flat(6, 107.5, 107.9)
        ch.walk(109.4)
        shallow = ch.to(AOI + 0.2)            # 価格から 0.3
        deep = ch.to(AOI + 1.5)               # 価格から 1.6
        atr = atr_series(ch.bars, 14)
        evs = detect(ch.bars, atr, find_reactions(ch.bars, atr), p)
        return [e["b"] for e in evs if e["dir"] == "long"], shallow, deep, atr
    b6, shallow, deep, atr = run(PARAMS_V6)
    assert shallow in b6
    k = 0.9 / atr[shallow - 1]                            # 価格から 0.3 と 1.6 の間
    v, _, _, _ = run(dict(PARAMS_V6, brk=0.0, brk_price=k))
    assert shallow not in v and deep in v
    same, _, _, _ = run(dict(PARAMS_V6, brk_price=None))
    assert same == b6                                     # brk_price を使わなければ第6版と同じ


def test_default_is_v7_and_differs_from_v6_only_in_the_break_rule():
    """第7版（既定）は、第6版のブレイクの規則だけを変えたもの（AOI検出 §5.3）。"""
    assert VERSION == 7 and PARAMS is PARAMS_V7
    diff = {k for k in PARAMS_V6 if PARAMS_V6[k] != PARAMS_V7[k]}
    assert diff == {"brk", "brk_price"}
    assert PARAMS_V7["brk"] == 0.0 and PARAMS_V7["brk_price"] == 0.32


def test_v7_waits_for_close_0_32_atr_beyond_the_aoi_price():
    """第7版：上端は越えたが AOIの価格から 0.32×ATR に届かない終値はブレイクにせず、届いた足をブレイクにする。"""
    ch = base()
    reaction(ch, AOI)
    ch.flat(8, 107.5, 107.9)
    reaction(ch, AOI - 0.2)                   # AOIの価格（中央値）は 109.9
    ch.flat(6, 107.5, 107.9)
    ch.walk(109.4)
    atr = atr_series(ch.bars, 14)
    A = atr[len(ch.bars) - 1]
    shallow = ch.to(109.9 + 0.2 * A)          # 価格から 0.2×ATR（上端 110 は越える）
    deep = ch.to(109.9 + 0.6 * A)             # 価格から 0.6×ATR
    atr = atr_series(ch.bars, 14)
    assert ch.bars[shallow]["c"] > AOI
    b7 = [e["b"] for e in detect(ch.bars, atr, find_reactions(ch.bars, atr), PARAMS_V7) if e["dir"] == "long"]
    b6 = [e["b"] for e in detect(ch.bars, atr, find_reactions(ch.bars, atr), PARAMS_V6) if e["dir"] == "long"]
    assert shallow not in b7 and deep in b7
    assert shallow in b6
