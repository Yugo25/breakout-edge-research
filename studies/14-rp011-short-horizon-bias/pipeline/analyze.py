"""RP-011 の集計（計画 §4）。work/rp011/z_<sym>.csv.gz を読み、T と C0・C2 の差を出す。
区間：週単位のブロック・ブートストラップ（2,000回、シード 20261205。RP-010 の boot_diff を使う）。
出力：studies/14-rp011-short-horizon-bias/results/summary.md・fig_path_2h.png・trials.csv
"""
import csv
import datetime as dt
import gzip
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
_s = importlib.util.spec_from_file_location("rp010_an", ROOT / "studies/13-rp010-1h-break-bias/pipeline/analyze.py")
R10 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R10)
boot_diff = R10.boot_diff

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
CUTS = np.array([0.53998, 0.9354, 1.39936, 2.1356])    # RP-010 と同じ層の境目
KS, HS, OFFS, MOVES = (0.25, 0.5, 0.7, 1.0), (60, 120), (0, 15, 30), (5, 15, 30, 60, 120)
MAIN = "z_0.7_120_0"
OUT = ROOT / "studies/14-rp011-short-horizon-bias/results"
INK, INK2, GRID, BLUE, ORANGE = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"


def load():
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp011/z_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["era"] = np.where(ts.dt.year <= 2022, "2015〜2022", "2025〜2026")
    return d


def pt(r, pct=True):
    if pct:
        return (f"{100 * r['mT']:.1f}%（{r['nT']:,}） | {100 * r['mC']:.1f}% | {100 * r['d']:+.1f}pt | "
                f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}")
    return f"{r['mT']:+.3f}A（{r['nT']:,}） | {r['mC']:+.3f}A | {r['d']:+.3f}A | {r['ci95'][0]:+.3f}〜{r['ci95'][1]:+.3f}"


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Noto Sans CJK JP", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.spines.top": False, "axes.spines.right": False})
    d = load()
    rng = np.random.default_rng(20261205)
    T, N = d[d.r6 == 1], d[d.r6 == 0]
    C2 = N[N.prev_up == 1]
    trials = []
    L = ["# RP-011 の結果：R6 の 1h の確定ブレイクのあと1〜2時間、1分足の規模の偏り（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/14-rp011-short-horizon-bias/plan.md`（結果を見る前にコミット、`6ff8bb1`）。",
         "期間：探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy）、SPXUSD（HistData）。スプレッドは含めない。",
         "Z_k_h_o：確定から o 分後の1分足の始値を起点に、h 分以内に +kA と −kA（A＝1h の ATR）のどちらが先か。偏りがなければ 50%。",
         "区間：銘柄×週のブロック・ブートストラップ（2,000回）。C2 は実体の層で T にそろえる（RP-010 と同じ境目）。", "",
         "## 1. 件数と、判定から外れた割合（主の Z：±0.7A・120分・確定の時点）", "",
         "| | T | C0 |", "|---|---|---|",
         f"| 足×向き | {len(T):,} | {len(N):,} |",
         f"| 起点の1分足がない（確定から5分以内に足がない） | {100 * (1 - T.ok_0.mean()):.1f}% | {100 * (1 - N.ok_0.mean()):.1f}% |",
         f"| 同じ1分足で ±0.7A の両方 | {100 * T.tie_main.mean():.2f}% | {100 * N.tie_main.mean():.2f}% |",
         f"| 120分以内にどちらにも届かない | {100 * ((T.ok_0 == 1) & T[MAIN].isna() & (T.tie_main == 0)).mean():.1f}% | "
         f"{100 * ((N.ok_0 == 1) & N[MAIN].isna() & (N.tie_main == 0)).mean():.1f}% |", ""]

    r0 = boot_diff(T, N, MAIN, rng)
    r2 = boot_diff(T, C2, MAIN, rng, CUTS)
    j = "0 を含まない" if (r0["ci95"][0] > 0 or r0["ci95"][1] < 0) else "0 を含む"
    L += ["## 2. 主の比較（Z：±0.7A・120分・確定の時点、3銘柄合計）", "",
          "| 比較 | T | 対照 | 差 | 95% 区間 | 判定 |", "|---|---|---|---|---|---|",
          f"| Δ0＝T − C0 | {pt(r0)} | {j} |", f"| Δ2＝T − C2（副） | {pt(r2)} | （判定に使わない） |", ""]
    trials += [("C0", MAIN, "合計", r0), ("C2", MAIN, "合計", r2)]

    L += ["## 3. 格子（k × 時間 × 起点、3銘柄合計。24通りを見ているので、どれかが 0 を含まないのは偶然でも起こる）", "",
          "| 起点 | 時間 | k | T | C0 | 差 T−C0 | 95% 区間 | 差 T−C2 | 95% 区間 |", "|---|---|---|---|---|---|---|---|---|"]
    grid = {}
    for off in OFFS:
        for h in HS:
            for k in KS:
                c = f"z_{k}_{h}_{off}"
                a0, a2 = boot_diff(T, N, c, rng), boot_diff(T, C2, c, rng, CUTS)
                grid[(off, h, k)] = (a0, a2)
                L.append(f"| +{off}分 | {h}分 | {k} | {100 * a0['mT']:.1f}%（{a0['nT']:,}） | {100 * a0['mC']:.1f}% | {100 * a0['d']:+.1f}pt | "
                         f"{100 * a0['ci95'][0]:+.1f}〜{100 * a0['ci95'][1]:+.1f} | {100 * a2['d']:+.1f}pt | {100 * a2['ci95'][0]:+.1f}〜{100 * a2['ci95'][1]:+.1f} |")
                if c != MAIN:
                    trials += [("C0", c, "合計", a0), ("C2", c, "合計", a2)]
    n0 = sum((v[0]["ci95"][0] > 0) or (v[0]["ci95"][1] < 0) for v in grid.values())
    L += ["", f"T − C0 の区間が 0 を含まない組み合わせ：{n0}／{len(grid)}。"]

    L += ["", "## 4. 確定からの平均の動き（d·(価格 − 確定直後の値)÷A）", "",
          "| 経過 | T | C0 | 差 T−C0 | 95% 区間 | 差 T−C2 | 95% 区間 |", "|---|---|---|---|---|---|---|"]
    for mm in MOVES:
        c = f"m_{mm}"
        a0, a2 = boot_diff(T, N, c, rng), boot_diff(T, C2, c, rng, CUTS)
        L.append(f"| {mm}分 | {a0['mT']:+.3f}A | {a0['mC']:+.3f}A | {a0['d']:+.3f}A | {a0['ci95'][0]:+.3f}〜{a0['ci95'][1]:+.3f} | "
                 f"{a2['d']:+.3f}A | {a2['ci95'][0]:+.3f}〜{a2['ci95'][1]:+.3f} |")
        trials += [("C0", c, "合計", a0), ("C2", c, "合計", a2)]

    L += ["", "## 5. 銘柄・期間・時間帯ごと（主の Z）", "", "| 区分 | T | C0 | 差 | 95% 区間 |", "|---|---|---|---|---|"]
    for nm, m in [(s, d.sym == s) for s in SYMS] + [(e, d.era == e) for e in ("2015〜2022", "2025〜2026")] + [("NY 12〜17時の確定を除く", d.nyblk == 0)]:
        r = boot_diff(d[m & (d.r6 == 1)], d[m & (d.r6 == 0)], MAIN, rng)
        L.append(f"| {nm} | {pt(r)} |")
        trials.append(("C0", MAIN, nm, r))

    # 図：5分ごとの平均の道筋（T と、層でそろえた C2）
    P, keep = [], []
    for s in SYMS:
        z = np.load(ROOT / f"work/rp011/path_{s}.npz")
        P.append(z["P"])
        mins = z["minutes"]
    P = np.vstack(P)
    isT = (d.r6 == 1).values
    isC2 = ((d.r6 == 0) & (d.prev_up == 1)).values
    sT, sC = np.searchsorted(CUTS, d.x_body.values), np.searchsorted(CUTS, d.x_body.values)
    wk = d.week.values
    u, inv = np.unique(wk, return_inverse=True)

    def weekly(mask):
        S = np.zeros((len(u), len(mins)))
        Nn = np.zeros((len(u), len(mins)))
        X = np.nan_to_num(P[mask].astype(float))
        np.add.at(S, inv[mask], X)
        np.add.at(Nn, inv[mask], ~np.isnan(P[mask]))
        return S, Nn

    ST, NT = weekly(isT)
    pick = rng.integers(0, len(u), (1000, len(u)))
    bsT = ST[pick].sum(1) / NT[pick].sum(1)
    muT = ST.sum(0) / NT.sum(0)
    w = np.bincount(sT[isT], minlength=5) / isT.sum()
    muC = np.zeros(len(mins))
    for kk in range(5):
        S, Nn = weekly(isC2 & (sC == kk))
        muC += w[kk] * S.sum(0) / Nn.sum(0)
    fig, ax = plt.subplots(figsize=(7.5, 3.8), dpi=150)
    ax.fill_between(mins, np.percentile(bsT, 2.5, 0), np.percentile(bsT, 97.5, 0), color=BLUE, alpha=0.15, lw=0)
    ax.plot(mins, muT, color=BLUE, lw=2, label=f"R6 のブレイク後（{int(isT.sum()):,}件、帯は 95% 区間）")
    ax.plot(mins, muC, color=ORANGE, lw=2, label="強く閉じた足（実体をそろえた C2）")
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("確定からの経過（分）")
    ax.set_ylabel("抜けた向きの動き（÷1h ATR）")
    ax.set_xticks(range(0, 121, 15))
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.16), ncol=2)
    ax.set_title("確定から2時間の平均の動き（探索期間、3銘柄。偏りがなければ 0）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_path_2h.png")
    plt.close(fig)
    L += ["", "図：`fig_path_2h.png`（5分ごとの平均の道筋。C0 は定義上ほぼ 0 なので描かない）。"]

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    tp = OUT / "trials.csv"
    new = not tp.exists()
    with open(tp, "a", newline="") as fh:
        wr = csv.writer(fh)
        if new:
            wr.writerow(["date", "split", "control", "outcome", "subset", "nT", "nC", "mean_T", "mean_C", "diff", "lo95", "hi95"])
        for cn, y, sub, r in trials:
            wr.writerow([dt.date.today().isoformat(), "explore", cn, y, sub, r["nT"], r["nC"], f"{r['mT']:.4f}", f"{r['mC']:.4f}",
                         f"{r['d']:.4f}", f"{r['ci95'][0]:.4f}", f"{r['ci95'][1]:.4f}"])


if __name__ == "__main__":
    main()
