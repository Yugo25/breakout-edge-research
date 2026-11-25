"""RP-002（ブレイク足の形）の共通設定。

事象と成果は RP-001 のパイプラインの出力（AOI検出 第6版の事象、v0.7 の伸びのテーブル）を使う。
先に bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh を実行しておくこと。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

WORK = ROOT / "work/rp002"
RESULTS = ROOT / "studies/02-rp002-breakbar-shape/results"
WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

RP001_EVENTS = ROOT / "work/rp001/aoi_events.json"     # AOI検出 第6版の事象
RP001_EXT = ROOT / "work/rp001/ext_table.csv"           # 伸び（固定の否定線を含む）。RP-001 v0.7
TABLE = WORK / "shape_table.csv"

TRAIN_YEARS = range(2015, 2023)     # 学習用（探索期間の 2015〜2022年）だけを使う（RP-002 §2）
SEED = 20261106
B_BOOT = 2000

# 売買の設定（RP-001 と同じ。docs/algorithms/outcome-rules.md）
SPREAD = 0.35
SL_EXTRA_ATR = 0.05
HORIZON = 24
