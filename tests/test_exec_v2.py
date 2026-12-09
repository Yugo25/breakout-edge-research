"""1分足の執行 v2 の候補（exec_ltf.eq_structure_v2、docs/algorithms/exec-1m-v2.md）の検査。"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout import exec_ltf as X  # noqa: E402


def bars(highs, depth=1.0):
    """高値の並びから、安値＝高値 − depth の足を作る（買いの向き）。"""
    h = np.array(highs, float)
    return h, h - depth


def test_two_rebounds_after_close_make_a_line():
    # 0〜9：上げてくる。10・15 で 105 に届き、間と 16〜19 で 103 まで押す。確定は 12。
    hs = [100, 101, 102, 103, 104, 104, 104, 104, 104, 104, 105, 104, 103.8, 104, 104.5, 105, 104, 103.8, 104, 104]
    h, l = bars(hs, depth=0.5)
    r = X.eq_structure_v2(h, l, j0=12, j=20, lo=0, a=1.0, tol=0.6, bounce=1.0, span=3, piv=1)
    assert r is not None and r[0] == 105 and r[1] == 10


def test_lone_high_is_not_a_line():
    hs = [100, 101, 102, 103, 104, 106, 104, 103, 103, 103.5, 103, 103, 103]
    h, l = bars(hs, depth=0.5)
    assert X.eq_structure_v2(h, l, j0=6, j=13, lo=0, a=1.0, tol=0.6, bounce=1.0, span=3, piv=1) is None


def test_post_close_retest_required():
    # 2回の反発は確定（j0=12）の前だけ。確定後は押していない → M4 で使わない。M4 を切れば使う
    hs = [100, 102, 104, 105, 104, 103, 104, 105, 104, 103.5, 104.5, 104.8, 104.9, 104.9, 104.9]
    h, l = bars(hs, depth=0.3)
    args = dict(j0=12, j=15, lo=0, a=1.0, tol=0.6, bounce=1.0, span=3, piv=1)
    assert X.eq_structure_v2(h, l, post=True, **args) is None
    assert X.eq_structure_v2(h, l, post=False, **args) is not None


def test_atr_ltf():
    h = np.array([2.0, 3.0, 4.0])
    l = np.array([1.0, 2.0, 3.0])
    c = np.array([1.5, 2.5, 3.5])
    assert abs(X.atr_ltf(h, l, c, 3, n=14) - 1.5) < 1e-12   # TR：足1 = max(1, 1.5, 0.5)=1.5、足2 = 1.5


def test_v21_skips_lone_spike_and_uses_line_below():
    # 4 で 108 に1回だけ飛び出し、終値でも越えた（足4の終値 107.5）。その後 105 で2回止められる
    h = np.array([100, 102, 104, 106, 108, 105, 104, 103, 104, 105, 104, 103, 104, 104.5, 104], float)
    c = h - 0.5
    l = h - 1.2
    bt = np.maximum(c, h - 0.8)
    r = X.eq_structure_v21(h, bt, l, c, j0=6, j=15, lo=0, a=1.0, tol=0.6, bounce=1.0, span=3, piv=1, body=False)
    assert r is not None and r[0] == 105


def test_v21_prefers_body_line_when_more_bars_align():
    # ヒゲ先 106 は2本（2・7）だけ。実体の上端 105.5 は4本（2・3・7・8）そろう
    h = np.array([102, 104, 106, 105.6, 104, 103, 104, 106, 105.6, 104, 103, 103.5], float)
    bt = np.array([101.5, 103.5, 105.5, 105.5, 103.5, 102.5, 103.5, 105.5, 105.5, 103.5, 102.5, 103], float)
    l = h - 2.0
    c = bt
    args = dict(j0=9, j=12, lo=0, a=1.0, tol=0.3, bounce=1.0, span=3, piv=1)
    assert X.eq_structure_v21(h, bt, l, c, body=False, **args)[0] == 106
    assert X.eq_structure_v21(h, bt, l, c, body=True, **args)[0] == 105.5


# --- eq17：1分足に v1.7 の EQ 検出を当てる執行（2026-11-24、本人の案）
def _eq17_case(lead_min, window_min=30, **kw):
    """test_method_v1 の形（高値 100 付近に2回タッチ → 103 で確定ブレイク）を1分足として使う。
    1h の確定（t0）を、1分足のブレイク足の lead_min 分前に置く。"""
    from test_method_v1 import _shape
    bars = _shape() + [dict(o=103.0, h=103.2, l=102.8, c=103.0)] * 30
    t = np.array([60 * i for i in range(len(bars))], float) + 3600 * 1000
    O, H, L_, C = (np.array([b[k] for b in bars], float) for k in "ohlc")
    jb = 198                                              # 1分足のブレイク足
    t0 = t[jb] - 60 * lead_min
    e = dict(tb=t0 - 3600, L=90.0, A=2.0, Lb=50.0)
    p = dict(X.P_EXEC, struct="eq17", ny_block=None, skip_gap=False, window_min=window_min, rr_min=1.1)
    p.update(kw)
    return X.simulate(t, O, H, L_, C, 1, e, (np.array([]), np.array([])), 0.01, 1, p), jb, C


def test_eq17_enters_on_1m_eq_break_within_window():
    r, jb, C = _eq17_case(lead_min=5)
    assert r["skip"] == "" and r["j"] == jb and abs(r["entry"] - (C[jb] + 0.01)) < 1e-9
    assert abs(r["eq"] - 99.6) < 0.3                       # 1h の検出と同じ線（test_eq_break_detected_with_two_touches_and_pullback）


def test_eq17_ignores_break_after_window():
    r, _, _ = _eq17_case(lead_min=40, window_min=30)       # ブレイクは確定から40分後：待つ時間の外
    assert r["skip"] == "構造なし"


def test_eq17_sl_from_range_uses_lowest_low_since_first_reaction():
    """v2_sl_from="range"（2026-11-25 本人の案）：SL の起点は、1分足の線の最初の反応からきっかけの足までの最安値。
    直前の谷（pivot）より深いか同じで、起点＝その範囲の安値の最小。"""
    from breakout.eqlevel import P_EQ, _pivots, break_at
    r0, jb, _ = _eq17_case(lead_min=5, rr_min=0.0)
    r1, _, _ = _eq17_case(lead_min=5, rr_min=0.0, v2_sl_from="range")
    from test_method_v1 import _shape
    bars = _shape() + [dict(o=103.0, h=103.2, l=102.8, c=103.0)] * 30
    O, H, L_, C = (np.array([b[k] for b in bars], float) for k in "ohlc")
    Bt = np.maximum(O, C)
    a = X.atr_ltf(H, L_, C, jb)
    sp = [(x, _pivots(x, P_EQ["k"])) for x in {"wick": [H], "body": [Bt], "both": [H, Bt]}[P_EQ["line"]]]
    first = break_at(H, Bt, C, O, sp, a, jb, P_EQ)["first"]
    assert r1["skip"] == "" and r1["j"] == r0["j"] == jb
    assert abs(r1["sl"] - (L_[first:jb + 1].min() - 0.01 - X.P_EXEC["v2_sl_buf"] * a)) < 1e-9
    assert r1["sl"] <= r0["sl"] + 1e-12


# --- r6m：1分足に R6 v1.1 の 1h 検出（eqrebound）を当てる執行（2026-11-24、本人の案）
def test_r6m_enters_on_the_1m_r6_break():
    """1分足の系列全体に eqrebound を通したときのブレイク足で入る（確定の200本前から当てても同じ足）。"""
    from breakout import eqrebound as R
    ROOT = Path(__file__).resolve().parents[1]
    import gzip, json
    b = json.load(gzip.open(ROOT / "data/ohlcv-oanda-2026-11/EURUSD_1h.json.gz"))["bars"]   # 1h の足を1分足に見立てる
    O, H, L_, C = (np.array(b[k], float) for k in "ohlc")
    t = np.array([60.0 * i for i in range(len(C))]) + 3600 * 1000
    brk = [x for x in R._run(t, O, H, L_, C, R._atr(H, L_, C), R.P_REB6) if 400 < x[0] < len(C) - 100]
    jb, top = brk[0][0], brk[0][1]
    e = dict(tb=t[jb] - 3600 - 60 * 3, L=float(L_[jb - 300:jb].min()), A=1.0, Lb=-1e9)
    p = dict(X.P_EXEC, struct="r6m", ny_block=None, skip_gap=False, rr_min=0.1, rmin_c=0.0, v2_burst=None)
    r = X.simulate(t, O, H, L_, C, 1, e, (np.array([]), np.array([])), 0.00001, 1, p)
    assert r.get("j") == jb and abs(r["eq"] - top) < 1e-12
