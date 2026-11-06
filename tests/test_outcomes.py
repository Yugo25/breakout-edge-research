"""売買の成果（src/breakout/outcomes.py の trade_for）の検査。値動きを手で作った小さなデータで、各ケースの成果を確かめる。

実行: python3 -m pytest tests/
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout.outcomes import trade_for  # noqa: E402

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
