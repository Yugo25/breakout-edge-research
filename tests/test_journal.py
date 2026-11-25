"""studies/05-trade-journal/pipeline/common.py の5分足のエントリー規則（docs/algorithms/journal-5m-entry.md）の検査。"""
import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location("journal_common", Path(__file__).resolve().parents[1] / "studies/05-trade-journal/pipeline/common.py")
_m = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_m)
entries_5m, resolve, shape = _m.entries_5m, _m.resolve, _m.shape


def bar(t, o, h, l, c):
    return dict(t=t, o=o, h=h, l=l, c=c)


BRK = bar(0, 100, 110, 99, 108)        # 買いのブレイク足：高値110、安値99、終値108
A = 10.0                               # SL = 99 - 0.5 = 98.5、基準の R = 9.5、TP = 117.5


def test_shape_wick_dir():
    s = shape(BRK, 1, A)
    assert abs(s["size_atr"] - 1.1) < 1e-9
    assert abs(s["wick_dir"] - 2 / 11) < 1e-9      # 上髭 110-108
    assert abs(s["wick_opp"] - 1 / 11) < 1e-9
    assert s["with_dir"] == 1


def test_resolve_same_bar_is_loss():
    m5 = [bar(0, 100, 120, 90, 100)] * 300
    assert resolve(m5, 0, 1, 100, 95, 105) == -1


def test_confirm_entry_and_limit():
    # 1本目で高値110を終値111で越える → 確認。そのあと108まで戻り、118まで上がる
    m5 = [bar(1, 108, 111.5, 107.5, 111), bar(2, 111, 111, 107.9, 108.5), bar(3, 108.5, 118, 108.4, 117.8)]
    m5 += [bar(4 + i, 117.8, 130, 117, 125) for i in range(300)]
    r = entries_5m(BRK, 1, A, m5, 0)
    assert r["triggered"] == 1 and r["conf_wait_min"] == 5
    assert abs(r["conf_extra_atr"] - 0.3) < 1e-9   # 111 - 108
    assert r["base"] == 1                          # 117.5 に先に届く
    assert r["confirm"] == 1                       # 111 + 12.5 = 123.5 に届く
    assert r["limit"] == 1                         # 108 まで戻って入り、117.5 に届く


def test_no_confirm_when_sl_first():
    m5 = [bar(1, 108, 109, 98, 98.6)] + [bar(2 + i, 98.6, 99, 97, 98) for i in range(300)]
    r = entries_5m(BRK, 1, A, m5, 0)
    assert r["triggered"] == 0 and r["confirm"] is None and r["base"] == -1


def test_short_mirror():
    brk = bar(0, 100, 101, 90, 92)                  # 売り：安値90、SL = 101 + 0.5
    m5 = [bar(1, 92, 92.5, 89, 89.5)] + [bar(2 + i, 89.5, 90, 70, 75) for i in range(300)]
    r = entries_5m(brk, -1, A, m5, 0)
    assert r["triggered"] == 1 and abs(r["conf_extra_atr"] - 0.25) < 1e-9
    assert r["base"] == 1 and r["confirm"] == 1
    assert r["limit"] == 0                          # 92 まで戻らずに TP 水準へ：取り逃し
