"""RP-001 の探索期間で試した設定を、試行の記録（results/rp001/trials.csv）にまとめる。

各段階のスクリプトが書き出した数値（results/rp001/stage*_*.csv）を、1行1試行の形にそろえる。
結果の良し悪しにかかわらず、すべての試行を残す（CLAUDE.md「守ること」4）。

使い方: python3 pipelines/rp001/trials.py
"""
import pandas as pd
from common import RESULTS

rows = []
rel = pd.read_csv(RESULTS / "stage2_reliability.csv")
for _, r in rel.iterrows():
    rows.append(dict(stage=2, source="stage2_reliability.csv", analysis=r["analysis"], setting=r["setting"],
                     role=r["role"], n=r["n"], estimator="",
                     result=f"r={r['r']:.3f}" + (f" [{r['r_lo']:.3f},{r['r_hi']:.3f}]" if pd.notna(r.get("r_lo")) else ""),
                     passed=r.get("passed")))
cfa = pd.read_csv(RESULTS / "stage2_cfa.csv")
for _, r in cfa.iterrows():
    res = f"loadings={r['loadings']}"
    if pd.notna(r["cr"]):
        res += f"; CR={r['cr']:.3f}; AVE={r['ave']:.3f}" + ("; heywood" if r["heywood"] == 1 else "")
    rows.append(dict(stage=2, source="stage2_cfa.csv", analysis=r["analysis"], setting=r["indicators"],
                     role=r["role"], n=r["n"], estimator=r["estimator"], result=res, passed=r["passed"]))
t = pd.DataFrame(rows)
t.insert(0, "trial", range(1, len(t) + 1))
t["passed"] = t["passed"].map(lambda v: "" if pd.isna(v) else int(v))
t.to_csv(RESULTS / "trials.csv", index=False)
print(f"{RESULTS / 'trials.csv'}: {len(t)}件（主 {sum(t['role'] == '主')}・感度分析 {t['role'].str.startswith('感度').sum()}・"
      f"探索的 {sum(t['role'] == '探索的')}・その他 {sum(~t['role'].isin(['主', '探索的']) & ~t['role'].str.startswith('感度'))}）")
