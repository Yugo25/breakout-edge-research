"""exec_5m.py（5分足を執行足にした検証）の約定と決済の決まりの検査。"""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
sys.path.insert(0, str(ROOT / "src"))


@pytest.fixture(scope="module")
def E():
    saved = sys.argv
    sys.argv = sys.argv[:1]
    import exec_5m
    sys.argv = saved
    return exec_5m


def arrs(bars):
    """bars：(始値, 高値, 安値, 終値) の並び → 買いの向きの (高値, 安値, 始値, 終値)。"""
    o, h, l, c = (np.array(x, float) for x in zip(*bars))
    return h, l, o, c


def one(E, X, k, entry, kind, sl, tp, spread=0.0, d=1, La=100.0, A=1.0):
    net, risk = E.evaluate(X, k, entry, kind, La, A, len(X[0]), spread, d)
    return net[E.STRUCTS.index((sl, tp))], risk[E.STRUCTS.index((sl, tp))]


def test_same_bar_sl_first(E):
    """同じ5分足で SL と TP の両方に届いたら SL。"""
    X = arrs([(100, 100.2, 99.9, 100), (100, 101.5, 98.9, 100)])
    net, risk = one(E, X, 0, 100.0, "mkt", ("ent", 1.0), ("atr", 1.0))
    assert net == -1.0 and risk == 1.0


def test_tp_then_time_exit(E):
    X = arrs([(100, 100.2, 99.9, 100), (100, 100.6, 99.8, 100.5), (100.5, 101.2, 100.3, 101.1)])
    assert one(E, X, 0, 100.0, "mkt", ("ent", 1.0), ("atr", 1.0))[0] == 1.0
    assert one(E, X, 0, 100.0, "mkt", ("ent", 1.0), ("atr", 2.0))[0] == pytest.approx(1.1)     # 届かなければ最後の終値
    assert one(E, X, 0, 100.0, "mkt", ("ent", 0.5), ("r", 2.0))[0] == 2.0                       # 2R＝+1.0


def test_entry_bar_counts_sl_not_tp(E):
    """逆指値・指値が約定した足では、SL は数え、TP は数えない。"""
    X = arrs([(99.5, 101.5, 99.4, 101.2), (101.2, 101.3, 100.9, 101.0)])
    assert one(E, X, 0, 100.0, "stop", ("ent", 1.0), ("atr", 1.0))[0] == pytest.approx(1.0)     # TP は次の足で届く
    X = arrs([(99.5, 101.5, 98.9, 101.2), (101.2, 101.3, 100.9, 101.0)])
    assert one(E, X, 0, 100.0, "stop", ("ent", 1.0), ("atr", 1.0))[0] == -1.0                   # 約定した足の安値が SL 以下


def test_gap_through_sl_fills_at_open(E):
    X = arrs([(100, 100.2, 99.9, 100), (98.5, 98.7, 98.0, 98.2)])
    assert one(E, X, 0, 100.0, "mkt", ("ent", 1.0), ("atr", 1.0))[0] == pytest.approx(-1.5)


def test_min_risk_skips(E):
    X = arrs([(100, 100.2, 99.9, 100.0), (100, 100.4, 99.95, 100.3)])
    net, risk = one(E, X, 0, 100.0, "mkt", ("line", 0.1), ("r", 1.0), La=100.05)                # SL 99.95、リスク 0.05ATR < 0.1ATR
    assert np.isnan(net) and np.isnan(risk)


def test_spread_short_exits_on_ask(E):
    """売り（反転した向き）は ask で出る：反転した足から spread を引いた値で SL・TP を見る。"""
    # 実際の価格：100 で売り、bid の高値 100.95・spread 0.1 → ask 101.05 で SL（+1.0）に届く
    real = [(100, 100.1, 99.9, 100), (100, 100.95, 99.8, 100.5)]
    X = arrs([(-o, -l, -h, -c) for o, h, l, c in real])
    assert one(E, X, 0, -100.0, "mkt", ("ent", 1.0), ("atr", 1.0), spread=0.1, d=-1, La=-100.0)[0] == -1.0
    assert one(E, X, 0, -100.0, "mkt", ("ent", 1.0), ("atr", 1.0), spread=0.0, d=-1, La=-100.0)[0] != -1.0


def test_triggers(E):
    X = arrs([(99.0, 99.5, 98.9, 99.4), (99.4, 100.3, 99.3, 100.2), (100.2, 100.4, 99.6, 99.7), (99.7, 100.5, 99.65, 100.45)])
    assert E.t_stop(X, 0, 4, 100.0, 0.0) == (1, 100.0, "stop")
    assert E.t_stop(X, 0, 4, 100.0, 0.1)[1] == 100.0                      # 買いは ask が届く：bid の高値 100.3 + 0.1 ≥ 100
    assert E.t_close_above(X, 0, 4, 100.0, 0.1) == (1, pytest.approx(100.3), "mkt")
    assert E.t_limit(X, 2, 4, 99.8, 0.0) == (2, 99.8, "limit")
    assert E.t_limit(X, 2, 4, 99.5, 0.0) is None
    k, price, kind = E.t_pullback_confirm(X, 2, 4, 99.8, 99.0, 0.0)        # 99.8 まで押し、前の足の高値 100.4 を終値で超えた陽線
    assert (k, price, kind) == (3, 100.45, "mkt")
    assert E.t_pullback_confirm(X, 2, 4, 99.8, 99.62, 0.0) is None         # その前に下限を割った


def test_bh(E):
    q = E.bh([0.01, 0.04, 0.03, 0.5])
    assert q == pytest.approx([0.04, 0.0533333, 0.0533333, 0.5], rel=1e-4)
