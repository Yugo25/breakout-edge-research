"""RP-015 の集計（計画 §4）。work/rp015/trades.csv.gz を読む。
区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261209）。
出力：studies/18-rp015-close-entry-trades/results/summary.md・trials.csv
"""
import csv
import datetime as dt
import gzip
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
REL_MAX = 0.304
OUT = ROOT / "studies/18-rp015-close-entry-trades/results"
NB = 2000


def boot_mean(g, y, rng):
    g = g[g[y].notna()]
    keys, inv = np.unique(g["week"].values, return_inverse=True)
    S = np.bincount(inv, weights=g[y].values, minlength=len(keys))
    N = np.bincount(inv, minlength=len(keys)).astype(float)
    pick = rng.integers(0, len(keys), (NB, len(keys)))
    bs = S[pick].sum(1) / N[pick].sum(1)
    return dict(m=float(S.sum() / N.sum()), n=len(g), ci=np.percentile(bs, [2.5, 97.5]))


def fmt(r):
    return f"{r['m']:+.3f}R（{r['ci'][0]:+.3f}〜{r['ci'][1]:+.3f}）"


def main():
    D = pd.read_csv(gzip.open(ROOT / "work/rp015/trades.csv.gz"))
    ts = pd.to_datetime(D["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    D["week"] = D["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    D["era"] = np.where(ts.dt.year <= 2022, "2015〜2022", "2025〜2026")
    G = D[(D.strong == 1) & (D.rel <= REL_MAX)]
    Srest = D[(D.strong == 1) & (D.rel > REL_MAX)]
    rng = np.random.default_rng(20261209)
    trials = []

    def stat(g, y, name):
        r = boot_mean(g, y, rng)
        trials.append((name, y, r))
        return r

    main_r = stat(G, "e1_net", "主 G E1 スプレッド込み")
    j = "**基準を満たす**（下限 > 0）" if main_r["ci"][0] > 0 else "基準を満たさない（下限 ≤ 0）"
    L = ["# RP-015 の結果：強い足・浅い越えで、確定直後に入る取引（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/18-rp015-close-entry-trades/plan.md`（結果を見る前にコミット、`7f7ab7b`）。",
         "期間：探索期間。銘柄：XAUUSD・EURUSD（Dukascopy bid）、SPXUSD（HistData）。スプレッド：XAUUSD 0.35、EURUSD 0.00008、S&P 0.5。",
         "入る：確定直後の最初の1分足の始値（買いは ask）。E1＝SL・TP ±0.7A、120分。E2＝SL ブレイク足の反対側 −0.05A（最小 0.2A）、TP 1.5倍、120分。E3＝E1 を60分。",
         "区間：銘柄×週のブロック・ブートストラップ 95%（2,000回）。", "",
         "## 1. 主の数：群 G（強い足・rel ≤0.304）の E1、スプレッド込み", "",
         "| 群 | 取引 | 平均 R（95% 区間） | 判定 |", "|---|---|---|---|",
         f"| G | {main_r['n']:,} | {fmt(main_r)} | {j} |", ""]

    L += ["## 2. 群ごと・出口ごと", "",
          "| 群 | 出口 | 取引 | スプレッド込み | 払う前 | TP の割合 | SL の割合 | 時間切れ | スプレッド÷R（中央値） |",
          "|---|---|---|---|---|---|---|---|---|"]
    for gn, g in (("G 強い・浅い", G), ("強い・rel >0.304", Srest), ("T すべて", D)):
        for e in ("e1", "e2", "e3"):
            rn = stat(g, f"{e}_net", f"{gn} {e} net")
            rg = stat(g, f"{e}_gross", f"{gn} {e} gross")
            how = g[f"{e}_net_how"]
            sl_w = 0.7 if e != "e2" else None
            spr = (g.spread_A / (0.7 if sl_w else g.e2_sl_A)).median()
            L.append(f"| {gn} | {e.upper()} | {rn['n']:,} | {fmt(rn)} | {fmt(rg)} | {100 * (how == 'tp').mean():.1f}% | "
                     f"{100 * (how == 'sl').mean():.1f}% | {100 * (how == 'time').mean():.1f}% | {spr:.3f} |")

    L += ["", "## 3. 群 G の E1 を分けたもの", "", "| 区分 | 取引 | スプレッド込み | 払う前 | スプレッド÷R（中央値） |", "|---|---|---|---|---|"]
    for nm, msk in [(s, G.sym == s) for s in SYMS] + [(e, G.era == e) for e in ("2015〜2022", "2025〜2026")] + \
            [(f"{s} {e}", (G.sym == s) & (G.era == e)) for s in SYMS for e in ("2015〜2022", "2025〜2026")]:
        g = G[msk]
        if len(g) < 10:
            continue
        rn, rg = stat(g, "e1_net", f"G E1 net {nm}"), stat(g, "e1_gross", f"G E1 gross {nm}")
        L.append(f"| {nm} | {rn['n']:,} | {fmt(rn)} | {fmt(rg)} | {(g.spread_A / 0.7).median():.3f} |")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    tp = OUT / "trials.csv"
    new = not tp.exists()
    with open(tp, "a", newline="") as fh:
        wr = csv.writer(fh)
        if new:
            wr.writerow(["date", "split", "group", "outcome", "n", "mean_R", "lo95", "hi95"])
        for nm, y, r in trials:
            wr.writerow([dt.date.today().isoformat(), "explore", nm, y, r["n"], f"{r['m']:.4f}", f"{r['ci'][0]:.4f}", f"{r['ci'][1]:.4f}"])


if __name__ == "__main__":
    main()
