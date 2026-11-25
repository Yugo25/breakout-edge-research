"""entry_5m_swing.py（1h 確定ブレイクのあと、5分足のスイング抜けで入る形）の検査。"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="module")
def S():
    saved = sys.argv
    sys.argv = sys.argv[:1]
    import entry_5m_swing
    sys.argv = saved
    return entry_5m_swing


class Fake:
    def __init__(self, bars, t0=0):
        self.t = np.arange(len(bars)) * 300 + t0
        self.o, self.h, self.l, self.c = (np.array(x, float) for x in zip(*bars))

    def al(self, d):
        return (self.h, self.l, self.o, self.c) if d == 1 else (-self.l, -self.h, -self.o, -self.c)


def test_swing_highs(S):
    H = np.array([1, 2, 5, 2, 1, 3, 3, 1, 0], float)
    assert list(np.flatnonzero(S.swing_highs(H, 1))) == [2, 5]          # 同じ高さが右に続く山（5）は山、6 は左と同じなので山でない
    assert list(np.flatnonzero(S.swing_highs(H, 2))) == [2, 5]


def test_trade_cross_sl_tp(S):
    # 足 0〜11 がブレイク足の1時間（t=0〜3300）、足 12 から確定後。山は足 13（高値 12）、足 14・15・16 で確定（k=3）
    pre = [(10, 10.5, 9.5, 10)] * 12
    post = [(11, 11.5, 10.8, 11.2), (11.2, 12, 11, 11.5), (11.5, 11.6, 10.6, 10.8), (10.8, 11.0, 10.5, 10.7),
            (10.7, 11.2, 10.6, 11.0), (11.0, 12.4, 10.9, 12.2),                       # 足 17：前の終値 11.0 ≤ 12、終値 12.2 > 12 → きっかけ
            (12.2, 12.5, 12.0, 12.4), (12.4, 15.0, 12.3, 14.8)]                        # 足 19 で TP（12.2 + 1.5 × 1.7 = 14.75）
    m = Fake(pre + post)
    piv = S.swing_highs(m.h, 3)
    r = S.trade(m, piv, 0, 1, 9.5, 1.0, 0.0, 3)
    assert r["skip"] == "" and r["j"] == 17 and r["p"] == 13
    assert r["sl"] == pytest.approx(10.5) and r["R"] == pytest.approx(1.7)
    assert r["res"] == "TP" and r["net"] == pytest.approx(1.5)


def test_trade_negation(S):
    pre = [(10, 10.5, 9.5, 10)] * 12
    post = [(10, 10.2, 9.4, 9.6)] + [(9.6, 9.8, 9.5, 9.7)] * 10                     # 確定後すぐ、ブレイク足の安値 9.5 を割る
    m = Fake(pre + post)
    r = S.trade(m, S.swing_highs(m.h, 3), 0, 1, 9.5, 1.0, 0.0, 3)
    assert r["skip"] == "否定"
