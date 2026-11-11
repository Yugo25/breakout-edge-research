"""回帰テスト：整理や高速化でコードを変えても、固定した結果が変わらないことを確かめる。

基準は results/rp001/fingerprints.json（AOI検出の第6版を固定した時点の結果）と、
results/rp004/fingerprints.json（第7版を固定した時点の結果）。
全期間のデータでAOIを検出するので1〜2分かかる。速い検査だけなら: python3 -m pytest -m "not slow"
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from breakout.aoi import PARAMS_V6, PARAMS_V7, detect_events  # noqa: E402
from breakout.data import load_bars  # noqa: E402

FP = json.loads((ROOT / "results/rp001/fingerprints.json").read_text())


@pytest.mark.slow
def test_aoi_detection_v6_is_unchanged():
    events, _, _ = detect_events(load_bars(), PARAMS_V6)
    h = hashlib.sha256(json.dumps(events, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert len(events) == FP["aoi_detection_v6"]["n_events"]
    assert h == FP["aoi_detection_v6"]["sha256"]


FP7 = ROOT / "results/rp004/fingerprints.json"


@pytest.mark.slow
@pytest.mark.skipif(not FP7.exists(), reason="第7版の指紋がまだない")
def test_aoi_detection_v7_is_unchanged():
    fp = json.loads(FP7.read_text())["aoi_detection_v7"]
    events, _, _ = detect_events(load_bars(), PARAMS_V7)
    h = hashlib.sha256(json.dumps(events, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    assert len(events) == fp["n_events"]
    assert h == fp["sha256"]
