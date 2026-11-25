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
