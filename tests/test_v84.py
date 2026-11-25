"""第8.4版の候補（studies/06-aoi-v8-detection/pipeline/v84.py）の規則の検査。線 L=100、ATR=1 の作り物の足で確かめる。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studies/06-aoi-v8-detection/pipeline"))
import v84  # noqa: E402

L, A = 100.0, 1.0


def bar(h, body_hi, l=None, c=None):
    """高値 h、実体の上端 body_hi の足（陰線：始値 = 実体の上端）。安値と終値は省略時に下へ 1.0。"""
    c = body_hi - 0.4 if c is None else c
    l = min(c, body_hi) - 0.6 if l is None else l
    return dict(t=0, o=body_hi, h=h, l=l, c=c)


def away():
    return bar(98.5, 98.4, l=97.5, c=97.8)        # 線から 2×ATR 以上離れた足


def obj(bars, **kw):
    o = v84.Long84.__new__(v84.Long84)
    o.bars, o.p = bars, dict(v84.PARAMS_V84, **kw)
    return o


def state(bars, **kw):
    o = obj(bars, **kw)
    b = len(bars)
    bars.append(bar(101, 101, l=99.9, c=101))      # ブレイク足
    return o, o.line_state(b, L, A, set()), b


def test_contact_counts_pierce_but_not_near_miss():
    # 接触：ヒゲが線を 0.3 越えても実体が線の内側なら反応。線の 0.12 手前で止まったヒゲは反応にしない（F13）
    bars = [away(), bar(100.3, 99.8), away(), away(), bar(99.88, 99.5), away(), away(), bar(100.0, 99.9), away()]
    o, s, b = state(bars)
    assert s is not None
    assert s["reacts"] == [1, 7]
    assert s["pokes"] == []


def test_deep_pierce_is_a_poke():
    # ヒゲが 0.6×ATR より深く越えた足は、実体が線の内側でも、はみ出しとして線の良さから引く（F17）
    # （実体が 0.1×ATR より越えた足は、AOI が終わる幅 reset_k と同じなので、はみ出しではなくリセットになる）
    bars = [away(), bar(100.0, 99.8), away(), bar(100.8, 99.9), away(), bar(100.0, 99.9), away()]
    o, s, b = state(bars)
    assert s["pokes"] == [3]
    assert len(s["rebounds"]) == 2 and s["key"][0] == 2 - 1


def test_rebounds_need_departure_to_be_independent():
    # 反発の間に線から 1.25×ATR 離れていなければ同じ点（F14・F20）
    near = bar(99.4, 99.2, l=99.0, c=99.1)          # 線から 1.0×ATR しか離れない
    bars = [away(), away(), bar(100.0, 99.8), near, near, bar(100.0, 99.8), near, near, away(), away(), away()]
    o, s, b = state(bars)
    pts, ok, why = o.points(s, b, A)
    assert len(s["rebounds"]) == 2 and len(pts) == 1 and not ok


def test_open_episode_counts_as_point():
    # ブレイク直前に線で止まっていた足（まだ離れていない）も反発に数える（F10）
    bars = [away(), bar(100.0, 99.8), away(), away(), bar(100.0, 99.8), away(), away(), bar(100.1, 99.95, l=99.6, c=99.9)]
    o, s, b = state(bars)
    assert len(s["rebounds"]) == 3
    assert s["rebounds"][-1] == [7]


def test_return_touch_within_five_bars_is_not_a_point():
    # 2点（期間 5本）のあと 20本の空白、ブレイクの5本前に戻って触れた点は数えない（F15・F19）
    bars = [away(), bar(100.0, 99.8), away(), away(), away(), bar(100.0, 99.8)] + [away()] * 20 + \
           [bar(100.0, 99.8)] + [away()] * 4
    o, s, b = state(bars)
    pts, ok, why = o.points(s, b, A)
    assert len(s["rebounds"]) == 3 and len(pts) == 2 and not ok and why == "最後の点のあと空白が長い"
