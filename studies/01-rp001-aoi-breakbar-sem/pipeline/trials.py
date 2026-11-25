"""RP-001 の探索期間で試した設定を、試行の記録（studies/01-rp001-aoi-breakbar-sem/results/trials.csv）にまとめる。

各段階のスクリプトが書き出した数値（studies/01-rp001-aoi-breakbar-sem/results/stage*_*.csv）を、1行1試行の形にそろえる。
結果の良し悪しにかかわらず、すべての試行を残す（CLAUDE.md「守ること」4）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/trials.py
"""
import pandas as pd
from common import RESULTS

rows = []
rel = pd.read_csv(RESULTS / "stage2_reliability.csv")
for _, r in rel.iterrows():
    rows.append(dict(stage="2", source="stage2_reliability.csv", analysis=r["analysis"], setting=r["setting"],
                     role=r["role"], n=r["n"], estimator="",
                     result=f"r={r['r']:.3f}" + (f" [{r['r_lo']:.3f},{r['r_hi']:.3f}]" if pd.notna(r.get("r_lo")) else ""),
                     passed=r.get("passed")))
cfa = pd.read_csv(RESULTS / "stage2_cfa.csv")
for _, r in cfa.iterrows():
    res = f"loadings={r['loadings']}"
    if pd.notna(r["cr"]):
        res += f"; CR={r['cr']:.3f}; AVE={r['ave']:.3f}" + ("; heywood" if r["heywood"] == 1 else "")
    rows.append(dict(stage="2", source="stage2_cfa.csv", analysis=r["analysis"], setting=r["indicators"],
                     role=r["role"], n=r["n"], estimator=r["estimator"], result=res, passed=r["passed"]))
g = pd.read_csv(RESULTS / "stage4_gate.csv")
for _, r in g.iterrows():
    if r["analysis"].startswith("4a"):
        res = (f"OR/SD={r['OR']:.3f} [{r['OR_lo']:.3f},{r['OR_hi']:.3f}]; p={r['p']:.3f}; q={r['q']:.3f}; "
               f"top-bottom={r['top_bottom'] * 100:+.1f}pt [{r['tb_lo'] * 100:+.1f},{r['tb_hi'] * 100:+.1f}]")
        role, passed = "記述", None
    else:
        res = f"logloss={r['logloss']:.4f}; brier={r['brier']:.4f}; auc={r['auc']:.3f}"
        if pd.notna(r.get("dlogloss")):
            res += f"; dLL={r['dlogloss']:+.4f} [{r['dll_lo']:+.4f},{r['dll_hi']:+.4f}]"
        res += f"; top-bottom={r['top_bottom'] * 100:+.1f}pt [{r['tb_lo'] * 100:+.1f},{r['tb_hi'] * 100:+.1f}]"
        role = "関門" if r["setting"] == "M1" else ("基準" if r["setting"] == "M0" else "参考")
        passed = r.get("passed")
    rows.append(dict(stage="4", source="stage4_gate.csv", analysis=r["analysis"], setting=r["setting"], role=role,
                     n=r["n"], estimator="logistic", result=res, passed=passed))
e = pd.read_csv(RESULTS / "stage4_ext.csv")
for _, r in e.iterrows():
    if r["analysis"].startswith("4a"):
        res = (f"coef/SD={r['coef']:+.3f} [{r['coef_lo']:+.3f},{r['coef_hi']:+.3f}]; p={r['p']:.3f}; q={r['q']:.3f}; "
               f"top-bottom(hit1)={r['top_bottom'] * 100:+.1f}pt [{r['tb_lo'] * 100:+.1f},{r['tb_hi'] * 100:+.1f}]")
        role, passed, est = "記述", None, "ols"
    else:
        res = f"loss={r['loss']:.5f}"
        if pd.notna(r.get("delta")):
            res += f"; delta={r['delta']:+.5f} [{r['d_lo']:+.5f},{r['d_hi']:+.5f}]"
        res += f"; top-bottom(hit1)={r['top_bottom'] * 100:+.1f}pt [{r['tb_lo'] * 100:+.1f},{r['tb_hi'] * 100:+.1f}]"
        role = "関門" if (r["analysis"] == "4b 主な分析" and r["setting"] == "M_int") else r["role"]
        passed = r.get("passed")
        est = "logistic" if "ロジスティック" in r["analysis"] else "ols"
    rows.append(dict(stage="4 (v0.7)", source="stage4_ext.csv", analysis=r["analysis"], setting=r["setting"], role=role,
                     n=r["n"], estimator=est, result=res, passed=passed))
t = pd.DataFrame(rows)
t.insert(0, "trial", range(1, len(t) + 1))
t["passed"] = t["passed"].map(lambda v: "" if pd.isna(v) else int(v))
t.to_csv(RESULTS / "trials.csv", index=False)
print(f"{RESULTS / 'trials.csv'}: {len(t)}件（段階ごと：" + "、".join(f"段階{k} {v}件" for k, v in t['stage'].value_counts().sort_index().items()) + "）")
