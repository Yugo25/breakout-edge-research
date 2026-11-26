"""インジケーター「EQ Break R6 / exec 1m」（版 3.1）の1分足の処理の写し（tools/tradingview/check_port_r6_exec1m.py）が、
研究の実装（eqrebound ＋ exec_ltf.simulate）と、すべての事象で同じ判定・同じ入値・SL・TP・結果になることを確かめる。
SL の起点の2つの置き方（range＝版 3.1 の既定、pivot＝版 3.0）× 執行 eq17・R6 の4通り。
Dukascopy の XAUUSD 1分足（探索期間 2025-01〜2026-04）を使うので遅い。"""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_pine_r6_exec1m_port_matches_python():
    r = subprocess.run([sys.executable, str(ROOT / "tools/tradingview/check_port_r6_exec1m.py"), "--sym", "XAUUSD"],
                       capture_output=True, text=True, cwd=ROOT)
    assert r.returncode == 0, r.stdout + r.stderr
    assert r.stdout.count("158/158") == 4
