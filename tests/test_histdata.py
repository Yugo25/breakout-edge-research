"""HistData の変換（data/convert_histdata.py）と、銘柄ごとの提供元（breakout.data.data_src）の検査。"""
import datetime as dt
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import data_src, h1_path  # noqa: E402

spec = importlib.util.spec_from_file_location("convert_histdata", ROOT / "data/convert_histdata.py")
CH = importlib.util.module_from_spec(spec)
spec.loader.exec_module(CH)


def _utc(s):
    return int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())


def test_histdata_clock_follows_eu_dst(tmp_path):
    # 表示の時刻は UTC−5、欧州の夏時間（3月・10月の最終日曜）のあいだは UTC−4（2026-11-25 に OANDA と照合して決めた）
    rows = [
        "20250115 100000;1;2;0.5;1.5;0",   # 冬：UTC 15:00
        "20250318 100000;1;2;0.5;1.5;0",   # 米国は夏時間だが欧州はまだ冬：UTC 15:00
        "20250715 100000;1;2;0.5;1.5;0",   # 夏：UTC 14:00
        "20251029 100000;1;2;0.5;1.5;0",   # 欧州は冬に戻った（米国はまだ夏）：UTC 15:00
    ]
    p = tmp_path / "DAT_ASCII_SPXUSD_M1_2025.csv"
    p.write_text("\n".join(rows) + "\n")
    df = CH.read_csv([p])
    assert df["t"].tolist() == [_utc("2025-01-15T15:00"), _utc("2025-03-18T15:00"), _utc("2025-07-15T14:00"), _utc("2025-10-29T15:00")]


def test_data_source_per_symbol():
    assert data_src("SPXUSD") == "histdata"
    assert data_src("XAUUSD") == "dukascopy"
    assert h1_path("SPXUSD").parts[-2] == "ohlcv-1h-histdata"


def test_resample_htf_anchors_at_ny_17():
    # 4h 足の区切りは NY 17:00 から（冬：UTC 22:00、夏：UTC 21:00）。TradingView の OANDA の 4h 足と同じ
    from breakout.data import resample_htf
    def hours(start, n):
        t0 = _utc(start)
        return [dict(t=t0 + 3600 * i, o=i, h=i + 1, l=i - 1, c=i + 0.5, v=1) for i in range(n)]
    w = resample_htf(hours("2025-01-15T20:00", 8), 4)       # 冬：20・21 | 22〜01 | 02〜03
    assert [b["t"] for b in w] == [_utc("2025-01-15T20:00"), _utc("2025-01-15T22:00"), _utc("2025-01-16T02:00")]
    assert (w[1]["o"], w[1]["h"], w[1]["l"], w[1]["c"], w[1]["v"]) == (2, 6, 1, 5.5, 4)
    s = resample_htf(hours("2025-07-15T20:00", 3), 4)       # 夏：20 | 21・22
    assert [b["t"] for b in s] == [_utc("2025-07-15T20:00"), _utc("2025-07-15T21:00")]
