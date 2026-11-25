"""期間の分割（src/breakout/splits.py）の検査。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from breakout.splits import _ts, period_of, split_of  # noqa: E402


def test_periods_boundaries():
    assert period_of(_ts("2022-12-31"))[0] == "explore"
    assert period_of(_ts("2023-01-01"))[0] == "confirm"
    assert period_of(_ts("2026-04-28"))[0] == "purged"
    assert period_of(_ts("2026-06-01"))[0] == "holdout"
    assert period_of(_ts("2026-10-30"))[0] == "explore"


def test_forward_period():
    """RP-006 §4.1：2026-11-16 以降は前向き期間。探索期間はその前日で終わる。"""
    assert period_of(_ts("2026-11-15") + 23 * 3600)[0] == "explore"
    assert period_of(_ts("2026-11-16"))[0] == "forward"
    assert period_of(_ts("2027-06-01"))[0] == "forward"


def test_purge_at_forward_boundary():
    """成果の観測が探索期間と前向き期間の境をまたぐ事象は除く。"""
    t0 = _ts("2026-11-15") + 20 * 3600
    bars = [{"t": t0 + 3600 * i} for i in range(40)]
    assert split_of(bars, 0, 2) == "explore"
    assert split_of(bars, 0, 27) == "purged"
    assert split_of(bars, 10, 27) == "forward"
