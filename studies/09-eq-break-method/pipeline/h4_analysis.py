"""4h＋5分足の試行（docs/algorithms/exec-4h-5m.md）の集計：スプレッドを払う前、スワップの目安、期間・年ごと。
使い方: python3 studies/09-eq-break-method/pipeline/h4_analysis.py > studies/09-eq-break-method/results/h4_analysis_2026-11-25.txt"""
from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
T = ROOT / "studies/09-eq-break-method/results/trials"
rng = np.random.default_rng(20261125)
YEARS = 8 + 16 / 12 + 2.5 / 12   # 探索期間の長さ（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）の概算


def ci(df, col, B=2000):
    d = df.assign(day=df.sym + df.t0.str[:10]).groupby("day")[col].agg(["sum", "count"])
    s, c = d["sum"].to_numpy(), d["count"].to_numpy()
    idx = rng.integers(0, len(s), (B, len(s)))
    m = s[idx].sum(1) / c[idx].sum(1)
    return df[col].mean(), *np.percentile(m, [2.5, 97.5])


def f(x):
    return f"{x[0]:+.3f}R（{x[1]:+.3f}〜{x[2]:+.3f}）"


for name in ("h4-r6-eq17", "h4-v17-eq17"):
    t = pd.read_csv(next((T / name).glob("trades_5m_h4*.csv")))
    t = t[t.skip.isna()].copy()
    t["gross"] = t.net + t.spread_r
    days = t.hold / 1440
    for a in (0.03, 0.06):
        t[f"sw{int(a * 100)}"] = t.net - a * t.L * days / 365 / t.R
    t["per"] = np.where(t.t0 < "2023", "2015〜2022", "2025〜2026")
    print(f"# {name}\n")
    print("| 銘柄・期間 | 取引（年あたり） | Net R | 払う前 | スワップ 3% | スワップ 6% | スプレッド／R | 保有の中央値（時間） |")
    print("|---|---|---|---|---|---|---|---|")
    for sym in ("XAUUSD", "EURUSD", "SPXUSD", "合計"):
        s0 = t if sym == "合計" else t[t.sym == sym]
        for per in ("全体", "2015〜2022", "2025〜2026"):
            s = s0 if per == "全体" else s0[s0.per == per]
            if len(s) < 5:
                continue
            ny = f"（{len(s) / YEARS:.0f}）" if per == "全体" else ""
            print(f"| {sym} {per} | {len(s)}{ny} | {f(ci(s, 'net'))} | {f(ci(s, 'gross'))} | {s.sw3.mean():+.3f}R | {s.sw6.mean():+.3f}R | "
                  f"{s.spread_r.mean():.3f} | {s.hold.median() / 60:.1f} |")
    print()
    print("年ごと（Net R の平均、取引数）：")
    for sym in ("XAUUSD", "EURUSD", "SPXUSD"):
        s = t[t.sym == sym]
        g = s.groupby(s.t0.str[:4]).net.agg(["mean", "size"])
        print(f"- {sym}：" + "、".join(f"{r.Index} {r.mean:+.2f}（{r.size}）" for r in g.itertuples()))
    print()
