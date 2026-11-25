"""RP-006（studies/08-rp006-entry-timing/pipeline/analyze.py）の検査。"""
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "studies/08-rp006-entry-timing/pipeline"))
from analyze import first_hit, wait_bin  # noqa: E402


def test_first_hit():
    H = np.array([1.0, 1.2, 1.6, 1.0])
    L = np.array([0.9, 0.8, 1.0, 0.0])
    assert first_hit(H, L, 0, 4, 1.0, 0.5) == 1.0       # 3本目で 1.5 に届く
    assert first_hit(H, L, 3, 4, 1.0, 0.5) == 0.0       # 4本目で 0.5 を割る
    assert np.isnan(first_hit(np.array([2.0]), np.array([0.0]), 0, 1, 1.0, 0.5))   # 同じ足で両方
    assert np.isnan(first_hit(H, L, 0, 2, 1.0, 0.5))   # 届かない


def test_wait_bins_cover_5_to_120():
    assert all(wait_bin(w) for w in range(5, 121, 5))
    assert wait_bin(30) == "20〜30分" and wait_bin(35) == "35〜60分"
