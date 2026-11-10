"""pipelines/aoi_v8/diagnose_v84.py の検査：売買の形の計算が、成果の計算規則（outcomes.hit_kr）と一致すること。"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "pipelines/aoi_v8"))
sys.path.insert(0, str(ROOT / "src"))

import diagnose_v84 as D  # noqa: E402
from breakout.outcomes import hit_kr  # noqa: E402


def _bars():
    px = [100, 101, 102, 101.5, 103, 104, 102, 105, 106, 104, 107, 108, 106, 109, 110, 108, 111, 112, 110, 113]
    px = px * 4
    return [dict(t=1420070400 + 3600 * i, o=p, h=p + 1.2, l=p - 1.1, c=p + (0.6 if i % 3 else -0.5), v=100)
            for i, p in enumerate(px)]


def test_bracket_order():
    assert D._bracket([0.2, 1.5], [-0.3, -0.1], [0.1, 1.2], 1, 1) == 1
    assert D._bracket([0.2, 1.5], [-1.2, -0.1], [0.1, 1.2], 1, 1) == -1
    assert D._bracket([1.5], [-1.5], [0.0], 1, 1) == -1          # 同じ足で両方に触れたら負け
    assert D._bracket([0.2, 0.4], [-0.3, -0.1], [0.1, 0.3], 1, 1) == 0.3   # 期限切れは最後の終値


@pytest.mark.parametrize("d", [1, -1])
@pytest.mark.parametrize("k", [1.0, 2.0])
def test_trade_matches_hit_kr(d, k):
    bars = _bars()
    m = D.Market(bars)
    for b in range(20, 50):
        A = m.atr[b - 1]
        o = hit_kr(bars, b, d, A, 0.35, k, D.SL_EXTRA, D.HORIZON)
        t = D.trade(m, b, d, A, 0.35, ("close",), ("bar",), ("r", k))
        assert t["net"] == pytest.approx(o["net"])
        assert t["risk_atr"] == pytest.approx(o["risk_atr"])
