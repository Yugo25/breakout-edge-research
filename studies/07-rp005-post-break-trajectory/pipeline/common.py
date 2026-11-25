"""RP-005 のパイプラインで共通に使う設定と場所。

値は研究計画（studies/07-rp005-post-break-trajectory/plan.md）で決めたもの。変える場合は、先にそちらの
変更履歴に理由を書き、studies/07-rp005-post-break-trajectory/results/trials.csv に記録する。
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))

WORK = ROOT / "work/rp005"
RESULTS = ROOT / "studies/07-rp005-post-break-trajectory/results"
WORK.mkdir(parents=True, exist_ok=True)
RESULTS.mkdir(parents=True, exist_ok=True)

TABLE = WORK / "table.csv"                 # 事象・ランダム・ただの高値の1行1件の表
V86_TRADES = ROOT / "studies/06-aoi-v8-detection/results/v86_test/trades.csv.gz"

SYMBOLS = ("XAUUSD", "EURUSD")
HORIZON = 24
CUTS = (0, 1, 2, 4, 8, 12, 24)             # 時間の区切り（1h 足の本数）
K_BASE = 5                                  # 比較の相手：事象1件につき何本
SEED = 20261112
B_FIT = 500                                 # 段階1・3 のブートストラップ（モデルの当てはめを繰り返す）
B_EVAL = 2000                               # 段階4 のブートストラップ
OUTCOME_SPLITS = {"explore"}                # 成果を計算してよい区分（事前登録までは探索期間だけ）
TRAIN_YEARS = range(2015, 2023)             # 学習。探索期間のそれ以外が評価

AOI_COLS = ["rebounds", "points", "log_formation", "amp", "dep_last", "touch_rate", "log_gap_last", "sweep_x"]
BAR_COLS = ["bb_size", "bb_body", "bb_wick_brk", "bb_wick_opp", "pen", "open_below"]
CTX_NUM = ["atr_level", "ema200_dist", "ema50_slope", "pre_ret_24", "pre_ret_120", "pos_480", "log_room_120"]
CTX_CAT = ["sess", "sym"]

Y_COLS = [f"y{k}" for k in range(1, len(CUTS))]
Z_COLS = [f"z{k}" for k in range(1, len(CUTS))]
