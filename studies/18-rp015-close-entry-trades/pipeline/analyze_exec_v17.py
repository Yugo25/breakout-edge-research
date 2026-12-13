"""RP-015 追記 v0.3：群 G（強い足・rel ≤0.304）に、手法 v1.7 の1分足のきっかけ（v17）と v2.1（v21）を当てた取引の成績。
計画：studies/18-rp015-close-entry-trades/plan.md の追記 v0.3（成果を計算する前にコミット、78fe69c）。
入力：work/rp015/exec_<sym>_T.csv.gz（run_exec_v17.py）、work/rp014/features.csv.gz。
出力：studies/18-rp015-close-entry-trades/results/summary_v17.md（trials.csv に追記）
"""
import csv
import datetime as dt
import gzip
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
_s = importlib.util.spec_from_file_location("rp015_an", ROOT / "studies/18-rp015-close-entry-trades/pipeline/analyze.py")
A = importlib.util.module_from_spec(_s)
_s.loader.exec_module(A)
SYMS = A.SYMS
OUT = A.OUT


def main():
    ev = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp015/exec_{s}_T.csv.gz")) for s in SYMS], ignore_index=True)
    F = pd.read_csv(gzip.open(ROOT / "work/rp014/features.csv.gz"))[["sym", "b", "dir", "strong", "rel"]]
    D = ev.merge(F, on=["sym", "b", "dir"], how="inner")
    ts = pd.to_datetime(D["t0"], unit="s")
    iso = ts.dt.isocalendar()
    D["week"] = D["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    D["gross"] = D["net"] + D["spread_r"]
    rng = np.random.default_rng(20261209)
    trials = []
    G = D[(D.strong == 1) & (D.rel <= A.REL_MAX)]
    L = ["# RP-015 追記 v0.3：群 G に手法 v1.7 の1分足のきっかけ（v17）・v2.1（v21）を当てた取引（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/18-rp015-close-entry-trades/plan.md` 追記 v0.3（成果を計算する前にコミット、`78fe69c`）。",
         "きっかけ v17＝規則書 第1.3〜1.7版 §5（確定の90分前からの1分足の Equal High を、確定から30分以内に終値で抜けた足）。v21＝exec v2.1。ほかの設定（RR ≥1.1、TP 上限 3R、次の 1h の山、建値 0.8R、スプレッド）は v0.2 の eq17 と同じ。",
         f"R6 すべての取引の数：v17 {int(((D.exec == 'v17') & (D.skip.isna())).sum()):,}、v21 {int(((D.exec == 'v21') & (D.skip.isna())).sum()):,}。", ""]
    main_r = None
    L += ["| 群 | 執行 | 事象 | 入った | 入った割合 | スプレッド込み（95% 区間） | 払う前 | スプレッド÷R（中央値） | 勝ち（TP）の割合 |",
          "|---|---|---|---|---|---|---|---|---|"]
    for gn, g in (("G 強い・浅い", G), ("強い・rel >0.304", D[(D.strong == 1) & (D.rel > A.REL_MAX)]), ("R6 すべて", D)):
        for ex in ("v17", "v21"):
            x = g[g.exec == ex]
            tr = x[x.skip.isna()]
            rn = A.boot_mean(tr, "net", rng)
            rg = A.boot_mean(tr, "gross", rng)
            trials += [(f"{gn} {ex} net", "net", rn), (f"{gn} {ex} gross", "gross", rg)]
            if gn.startswith("G") and ex == "v17":
                main_r = rn
            L.append(f"| {gn} | {ex} | {len(x):,} | {len(tr):,} | {100 * len(tr) / max(len(x), 1):.0f}% | {A.fmt(rn)} | {A.fmt(rg)} | "
                     f"{tr.spread_r.median():.3f} | {100 * (tr.res == 'TP').mean():.0f}% |")
    j = "**基準を満たす**（下限 > 0）" if main_r["ci"][0] > 0 else "基準を満たさない（下限 ≤ 0）"
    L += ["", f"**E5（主）：群 G の v17、スプレッド込み {A.fmt(main_r)}、{main_r['n']:,}取引。{j}。**", "",
          "## 群 G の v17 を銘柄で分けたもの", "", "| 銘柄 | 取引 | スプレッド込み | 払う前 |", "|---|---|---|---|"]
    x = G[(G.exec == "v17") & G.skip.isna()]
    for s in SYMS:
        g = x[x.sym == s]
        rn, rg = A.boot_mean(g, "net", rng), A.boot_mean(g, "gross", rng)
        trials += [(f"G v17 net {s}", "net", rn), (f"G v17 gross {s}", "gross", rg)]
        L.append(f"| {s} | {rn['n']:,} | {A.fmt(rn)} | {A.fmt(rg)} |")
    skipped = G[(G.exec == "v17") & G.skip.notna()].skip.value_counts()
    L += ["", "群 G で v17 が入らなかった理由：" + "、".join(f"{k} {v}" for k, v in skipped.items())]
    (OUT / "summary_v17.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    with open(OUT / "trials.csv", "a", newline="") as fh:
        wr = csv.writer(fh)
        for nm, y, r in trials:
            wr.writerow([dt.date.today().isoformat(), "explore", nm, y, r["n"], f"{r['m']:.4f}", f"{r['ci'][0]:.4f}", f"{r['ci'][1]:.4f}"])


if __name__ == "__main__":
    main()
