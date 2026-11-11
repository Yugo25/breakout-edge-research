"""売買の成果（src/breakout/outcomes.py の trade_for・extension_for）の検査。値動きを手で作った小さなデータで、各ケースの成果を確かめる。

実行: python3 -m pytest tests/
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout.outcomes import hit_kr, trade_for  # noqa: E402

A, S = 1.0, 0.0   # ATR = 1、スプレッド 0（スプレッドの扱いは最後のケースで確かめる）


def bar(o, h, l, c):
    return dict(t=0, o=o, h=h, l=l, c=c)


def run(fut, d=1, spread=S, horizon=20):
    brk = bar(100, 102, 99.95, 101.95) if d == 1 else bar(100, 100.05, 98, 98.05)
    return trade_for([brk] + fut, 0, d, A, spread, horizon=horizon)


def close(a, b):
    return abs(a - b) < 1e-9


def test_trade_cases():
    # 買い：エントリー 101.95、SL = 99.95 - 0.05 = 99.90、R = 2.05
    R = 2.05
    # 1. 先に +1R（104.00）に届く
    o = run([bar(102, 104.1, 101.5, 104)])
    assert o["hit1R"] == 1 and o["hit2R"] == 0 and close(o["net_tp1"], 1) and o["bars_to_1r"] == 1, o
    # 2. 先に SL に届く
    o = run([bar(101, 101.5, 99.8, 100)])
    assert o["hit1R"] == 0 and close(o["net_tp1"], -1) and close(o["adverse_r"], 1) and o["bars_to_1r"] is None, o
    # 3. 同じ足で TP と SL の両方 → 負け
    o = run([bar(101, 104.5, 99.8, 102)])
    assert o["hit1R"] == 0 and close(o["net_tp1"], -1), o
    # 4. +2R（106.05）まで届く
    o = run([bar(102, 104.2, 101.6, 104), bar(104, 106.1, 103.9, 106)])
    assert o["hit1R"] == 1 and o["hit2R"] == 1 and close(o["net_tp2"], 2), o
    # 5. 期限切れ：20本の間どちらにも届かない → 最後の足の終値で決済
    fut = [bar(102, 102.5, 101.5, 102.2)] * 20
    o = run(fut)
    assert o["hit1R"] == 0 and close(o["net_tp1"], (102.2 - 101.95) / R), o
    # 6. 観測期間の外（21本目）で TP に届いても数えない
    o = run(fut + [bar(102, 110, 101.9, 109)])
    assert o["hit1R"] == 0, o
    # 7. 到達幅と逆行幅率：+0.5R まで伸び、−0.5R まで押してから SL
    o = run([bar(102, 101.95 + 0.5 * R, 101.9, 102), bar(102, 102.1, 101.95 - 0.5 * R, 101), bar(101, 101.2, 99.8, 100)])
    assert close(o["reach_r"], 0.5) and close(o["adverse_r"], 1), o
    # 8. 逆行幅率は +1R に届いた時点までで測る
    o = run([bar(102, 102.2, 101.95 - 0.3 * R, 102), bar(102, 104.1, 101.9, 104), bar(104, 104.2, 99.0, 99.5)])
    assert close(o["adverse_r"], 0.3) and o["hit1R"] == 1, o

    # 売り：エントリー 98.05、SL = 100.05 + 0.05 = 100.10、R = 2.05、+1R = 96.00
    o = run([bar(98, 98.2, 95.9, 96)], d=-1)
    assert o["hit1R"] == 1 and close(o["net_tp1"], 1), o
    o = run([bar(98, 100.2, 97.5, 99)], d=-1)
    assert o["hit1R"] == 0 and close(o["net_tp1"], -1), o

    # スプレッド 0.35：買いは ask（終値 + 0.35）で入り、SL はさらにスプレッド分外
    o = run([bar(102, 105, 101.5, 104.5)], spread=0.35)
    assert close(o["risk_atr"], (101.95 + 0.35) - (99.95 - 0.35 - 0.05)), o
    # 売りは bid で入り、ask（bid + 0.35）で決済。ask の安値が +1R に届くには bid の安値がその 0.35 下まで必要
    R_s = (100.05 + 0.35 + 0.05) - 98.05
    tp_bid = 98.05 - R_s - 0.35
    o = run([bar(98, 98.2, tp_bid + 0.01, 97)], d=-1, spread=0.35)
    assert o["hit1R"] == 0, o
    o = run([bar(98, 98.2, tp_bid - 0.01, 97)], d=-1, spread=0.35)
    assert o["hit1R"] == 1, o


# ---------- 伸び（研究計画 v0.7、outcome-rules.md §3） ----------
import pytest  # noqa: E402
from breakout.outcomes import extension_for  # noqa: E402


def _bars(rows):
    return [dict(t=i, o=o, h=h, l=l, c=c) for i, (o, h, l, c) in enumerate(rows)]


def test_extension_long_until_denial():
    # ブレイク足 b=0：安値 99、終値 100。スプレッド 0、余裕 0 → 否定の線 99。A_f = 2
    bars = _bars([(99.5, 100.2, 99.0, 100.0),
                  (100.0, 102.5, 99.8, 102.0),     # +2.5 → ext 1.25、+1×A_f(102) に到達
                  (102.0, 104.4, 101.0, 101.5),    # +4.4 → ext 2.2、+2×A_f(104) に到達
                  (101.5, 106.0, 98.9, 99.0),      # 否定（安値 98.9 ≤ 99）。この足の高値は数えない
                  (99.0, 110.0, 98.0, 109.0)])
    r = extension_for(bars, 0, 1, A=1.0, A_f=2.0, spread=0.0, sl_extra_atr=0.0)
    assert r["ext"] == pytest.approx(2.2)
    assert (r["ext_hit1"], r["ext_hit2"], r["denied"]) == (1, 1, 1)
    assert r["dist"] == pytest.approx(0.5)


def test_extension_same_bar_denial_does_not_count():
    bars = _bars([(99.5, 100.2, 99.0, 100.0), (100.0, 103.0, 98.0, 99.0)])
    r = extension_for(bars, 0, 1, A=1.0, A_f=2.0, spread=0.0, sl_extra_atr=0.0)
    assert (r["ext"], r["ext_hit1"], r["denied"]) == (0.0, 0, 1)


def test_extension_horizon_limits_observation():
    rows = [(99.5, 100.2, 99.0, 100.0)] + [(100.0, 100.5, 99.5, 100.0)] * 24 + [(100.0, 120.0, 99.5, 119.0)]
    r = extension_for(_bars(rows), 0, 1, A=1.0, A_f=2.0, spread=0.0, sl_extra_atr=0.0, horizon=24)
    assert r["ext"] == pytest.approx(0.25)
    assert r["denied"] == 0


def test_extension_short_uses_ask_and_mirrors():
    # 売り：ブレイク足の高値 101、終値 100（bid）。スプレッド 0.2 → 否定の線（ask）101.2、エントリー 100
    bars = _bars([(100.5, 101.0, 99.8, 100.0),
                  (100.0, 100.1, 97.7, 98.0),      # ask の安値 97.9 → 伸び 2.1
                  (98.0, 101.1, 97.0, 101.0)])     # ask の高値 101.3 ≥ 101.2 → 否定
    r = extension_for(bars, 0, -1, A=1.0, A_f=2.0, spread=0.2, sl_extra_atr=0.0)
    assert r["ext"] == pytest.approx(2.1 / 2.0)
    assert r["denied"] == 1
    assert r["dist"] == pytest.approx(1.2 / 2.0)


def test_extension_fixed_denial():
    bars = _bars([(99.5, 100.2, 95.0, 100.0), (100.0, 101.0, 98.5, 99.0)])   # 固定の線 100 − 1×2 = 98
    r = extension_for(bars, 0, 1, A=1.0, A_f=2.0, spread=0.0, sl_extra_atr=0.0, fixed_denial=1.0)
    assert r["denied"] == 0 and r["dist"] == pytest.approx(1.0) and r["ext"] == pytest.approx(0.5)


def test_hit_kr_matches_trade_for_and_handles_multiples():
    """§2.1：hit_kr は trade_for と同じエントリー・SL で、任意の倍数の TP に先に届くかを返す（両方向）。"""
    R = 2.05   # 買い：エントリー 101.95、SL 99.90
    fut = [bar(102, 104.1, 101.5, 104), bar(104, 105.0, 103.0, 104.5), bar(104.5, 112.3, 104.0, 112)]
    brk = bar(100, 102, 99.95, 101.95)
    assert hit_kr([brk] + fut, 0, 1, A, S, 1.0)["hit"] == trade_for([brk] + fut, 0, 1, A, S)["hit1R"] == 1
    # +1.5R = 105.025：2本目の高値 105.0 では届かず、3本目で届く
    o = hit_kr([brk] + fut, 0, 1, A, S, 1.5)
    assert o["hit"] == 1 and close(o["net"], 1.5) and close(o["risk_atr"], R)
    # +5R = 112.20：3本目の高値 112.3 で届く
    assert hit_kr([brk] + fut, 0, 1, A, S, 5.0)["hit"] == 1
    # 観測本数で切れたら期限切れ（resolved = 0、終値で決済）
    o = hit_kr([brk] + fut, 0, 1, A, S, 5.0, horizon=2)
    assert o["hit"] == 0 and o["resolved"] == 0 and close(o["net"], (104.5 - 101.95) / R)
    # 売りは trade_for と同じ（反転）
    brk_s = bar(100, 100.05, 98, 98.05)
    fut_s = [bar(98, 98.5, 95.9, 96)]
    assert hit_kr([brk_s] + fut_s, 0, -1, A, S, 1.0)["hit"] == trade_for([brk_s] + fut_s, 0, -1, A, S)["hit1R"]
