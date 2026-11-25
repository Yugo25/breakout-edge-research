"""RP-004（ブレイクの形：続伸するブレイクか）の共通設定。

AOIの検出は第7版（src/breakout/aoi.py の PARAMS_V7）。計画は studies/04-rp004-break-quality/plan.md。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

WORK = ROOT / "work/rp004"
RESULTS = ROOT / "studies/04-rp004-break-quality/results"
WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

EVENTS = WORK / "aoi_events.json"
EXT_HORIZON = 24                    # 主な成果（±1×ATR(形成時間) の先着）の観測本数。期間の分割の除外幅にも使う
OUTCOME_SPLITS = {"explore"}        # 成果を計算してよい区分（事前登録までは探索期間だけ）
SEED = 20261110
