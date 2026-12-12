"""裁量の相棒の測定（tools/partner/measure.py）の検査。研究（RP-014）と同じ定義で数値が出ることを確かめる。"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools/partner"))
import measure as M  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import load_bars  # noqa: E402

BARS = load_bars(ROOT / "data/ohlcv-1h-oanda/XAUUSD.json")
EV, A_ALL = RB.detect(BARS)


def _rp014(e, bars):
    """RP-014 の run.py と同じ式で D・rel・実体÷A・実体÷値幅。"""
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    b, d = e["b"], 1 if e["dir"] == "long" else -1
    A = A_ALL[b - 1]
    lo = L if d == 1 else -H
    D = (d * e["L"] - lo[e["s1"]:e["s2"] + 1].min()) / A
    u_H = ((H[b] - e["L"]) if d == 1 else (e["L"] - L[b])) / A
    return dict(D=D, rel=u_H / D, x_body=abs(C[b] - O[b]) / A, ratio=abs(C[b] - O[b]) / (H[b] - L[b]))


def test_window_of_220_bars_matches_full_history_and_rp014_formulas():
    """get-ohlcv で取る 220 本の窓でも、全期間で検出したのと同じ線・スイング・数値になる（向きは両方）。"""
    for e in [x for x in EV if x["dir"] == "long"][-3:] + [x for x in EV if x["dir"] == "short"][-3:]:
        lo = e["b"] - 220
        win = BARS[lo:e["b"] + 2]
        r = M.measure(win, e["b"] - lo, direction=e["dir"], line=e["L"], symbol="XAUUSD", now=win[-1]["t"])
        ref = _rp014(e, BARS)
        assert r["r6"] and abs(r["line"] - e["L"]) < 1e-9 and r["dir"] == e["dir"]
        for k in ("D", "rel", "x_body", "ratio"):
            assert abs(r[k] - ref[k]) < 1e-9, k


def test_line_not_recognised_by_r6_is_flagged_as_n1_suspect():
    e = [x for x in EV if x["dir"] == "long"][-1]
    lo = e["b"] - 220
    win = BARS[lo:e["b"] + 2]
    A = A_ALL[e["b"] - 1]
    r = M.measure(win, e["b"] - lo, direction="long", line=e["L"] + 2 * A, now=win[-1]["t"])
    assert not r["r6"] and r["N1_suspect"] and r["D"] is None


def test_ny_window_and_elapsed_minutes():
    """確定が NY 12:00〜17:00 なら N4、確定から30分を超えたら N8、15分以内なら項目2が2点。"""
    e = EV[-1]
    lo = e["b"] - 220
    win = BARS[lo:e["b"] + 2]
    tc = win[e["b"] - lo]["t"] + 3600
    r = M.measure(win, e["b"] - lo, direction=e["dir"], line=e["L"], now=tc + 10 * 60)
    hm = M.epoch_to_ny(tc)[-5:]
    assert r["gates"]["N4 時間帯"] == ("12:00" <= hm < "17:00")
    assert r["items"]["2 15分以内に入れそう"] == 2 and not r["gates"]["N8 時間切れ（30分）"]
    r = M.measure(win, e["b"] - lo, direction=e["dir"], line=e["L"], now=tc + 31 * 60)
    assert r["gates"]["N8 時間切れ（30分）"] and r["items"]["2 15分以内に入れそう"] == 0


def test_find_break_bar_skips_forming_bar():
    win = BARS[-50:]
    assert M.find_break_bar(win, now=win[-1]["t"] + 1800) == len(win) - 2
    assert M.find_break_bar(win, close_ny=M.epoch_to_ny(win[-3]["t"] + 3600)) == len(win) - 3
