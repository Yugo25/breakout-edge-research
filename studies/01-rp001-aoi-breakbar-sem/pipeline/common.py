"""RP-001 のパイプラインで共通に使う設定と場所。

設定の値は研究計画とプロトコルで決めたもの（studies/01-rp001-aoi-breakbar-sem/plan.md・protocol.md）。変える場合は、先にそちらの
変更履歴に理由を書く。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

WORK = ROOT / "work/rp001"          # 作り直せる中間データ（git の管理外）
RESULTS = ROOT / "studies/01-rp001-aoi-breakbar-sem/results"    # 記録として残す結果（git で管理）
WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

EVENTS = WORK / "aoi_events.json"
TABLE = WORK / "events_table.csv"
BASELINE = WORK / "baseline_table.csv"

SPREADS = (0.25, 0.35, 0.50)        # 主は 0.35 ドル。0.25 と 0.50 は感度分析
MAIN_SPREAD = 0.35
SL_EXTRA_ATR = 0.05                 # SL はブレイク足の安値（高値）から、スプレッド + 0.05ATR 外
HORIZON = 20                        # 成果の観測期間（本）
OUTCOME_SPLITS = {"explore"}        # 成果を計算してよい区分（事前登録までは探索期間だけ）
SEED = 20261105

# 段階4：探索期間の中の分け方（検証プロトコル 段階4）。モデルの修正は学習用だけで行い、
# 内部確認用（2025年以降の探索期間）は、モデルを固定する直前に1回だけ評価する。
TRAIN_YEARS = range(2015, 2023)
