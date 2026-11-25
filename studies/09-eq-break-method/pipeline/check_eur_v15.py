"""本人の EURUSD の指摘（cases_eur_v15.py、v1.5 への指摘）と、機械の検出・1分足の執行を突き合わせる。出力：studies/09-eq-break-method/results/cases_eur_v15.out

データは Dukascopy の EURUSD（1h と 1分足）。保留期間なので、入る足・水準・SL・TP と見送りの理由だけを比べ、成果（Net R）は出さない。
使い方: python3 studies/09-eq-break-method/pipeline/check_eur_v15.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from cases_eur_v15 import CASES, FORCE_1H  # noqa: E402
from check_gold_may import run_cases  # noqa: E402

TITLE = "# EURUSD 2026-05-25〜06-10：本人の指摘（EQ break v1.5）と機械の突き合わせ"

if __name__ == "__main__":
    run_cases("EURUSD", 0.00008, CASES, FORCE_1H, TITLE, "cases_eur_v15.out", digits=5)
