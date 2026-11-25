"""RP-003（ブレイクの確定基準）の共通設定。計画：studies/03-rp003-break-confirmation/plan.md。"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

WORK = ROOT / "work/rp003"
RESULTS = ROOT / "studies/03-rp003-break-confirmation/results"
WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

KS = (0.1, 0.3, 0.5, 1.0)          # ブレイクの抜け幅の下限（×ATR(14)）。0.1 が今の基準（第6版）
BASE = "k0.1_inner"
TRAIN_YEARS = range(2015, 2023)    # 学習用（探索期間の 2015〜2022年）だけを使う
SPREAD = 0.35
SL_EXTRA_ATR = 0.05
EXT_HORIZON = 24                   # 主な成果（±1×ATR(形成時間) の先着）の観測
TRADE_HORIZON = 20                 # 副次的な成果（+1R・Net R）の観測（RP-001 と同じ）
SEED = 20261107
B_BOOT = 2000


def events_path(k):
    return WORK / f"events_k{k}.json"
