"""RP-014 の集計（計画 §5）。work/rp014/features.csv.gz（T）と work/rp011/z_<sym>.csv.gz（C0）を読む。
区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261209。RP-010 の boot_diff）。
出力：studies/17-rp014-relative-overshoot/results/summary.md・fig_relative_overshoot.png・trials.csv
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
MAIN = "z_0.7_120_0"
Q_STRONG = (0.304, 0.667)        # 計画 §3（成果を見ずに計算した境目）
OUT = ROOT / "studies/17-rp014-relative-overshoot/results"
INK, INK2, GRID, BLUE, ORANGE = "#191919", "#666666", "#e6e6e6", "#257de0", "#f47230"


def add_week(d):
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["era"] = np.where(ts.dt.year <= 2022, "2015〜2022", "2025〜2026")
    return d


def pct(x):
    return f"{100 * x:.1f}%"


def ci(r):
    return f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}"


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Noto Sans CJK JP", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.spines.top": False, "axes.spines.right": False})
    T = add_week(pd.read_csv(gzip.open(ROOT / "work/rp014/features.csv.gz")))
    Z = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp011/z_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    C0 = add_week(Z[Z.r6 == 0].copy())
    rng = np.random.default_rng(20261209)
    trials = []

    def contrast(a, b, name, y=MAIN):
        r = boot_diff(a, b, y, rng)
        trials.append((name, y, r))
        return r

    S, W = T[T.strong == 1].copy(), T[T.strong == 0].copy()
    qs = np.quantile(S.rel, [1 / 3, 2 / 3])
    assert np.allclose(np.round(qs, 3), Q_STRONG), qs
    S["tr"] = np.searchsorted(qs, S.rel.values, side="right")
    qw = np.quantile(W.rel, [1 / 3, 2 / 3])
    W["tr"] = np.searchsorted(qw, W.rel.values, side="right")
    s_lo, s_mid, s_hi = (S[S.tr == k] for k in range(3))

    L = ["# RP-014 の結果：強いブレイク足のうち、EQ の規模に比べて浅く越えたものは伸びやすいか（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/17-rp014-relative-overshoot/plan.md`（結果を見る前にコミット、`b9f074e`）。",
         "期間：探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy）、SPXUSD（HistData）。スプレッドは含めない。",
         "Z：確定直後の1分足の始値から120分以内に、抜けた向きに +0.7A と −0.7A のどちらが先か（RP-011 と同じ）。偏りがなければ 50%。",
         "rel＝u_H÷D（高値が線を越えた幅 ÷ 2つの反応の間の押しの深さ）。強い足＝実体 ≥0.9354A かつ 実体÷値幅 ≥0.5。", "",
         "## 1. 事象", "",
         f"T＝{len(T):,}件。強い足 {len(S):,}件（Z が決まる {int(S[MAIN].notna().sum()):,}件）、弱い足 {len(W):,}件。",
         f"強い足の rel：中央値 {S.rel.median():.2f}、3分位の境目 {qs[0]:.3f}・{qs[1]:.3f}。D（押しの深さ）中央値 {S.D.median():.2f}A、形成の長さ中央値 {S.T_f.median():.0f}本。", ""]

    r = contrast(s_lo, s_hi, "主 Δrel 強い足 下 − 上")
    if r["ci95"][0] > 0:
        j = "**基準を満たす**（浅く越えた3分の1が高い）"
    elif r["ci95"][1] < 0:
        j = "区間は 0 を含まないが、向きが逆（深く越えたほうが高い）"
    else:
        j = "基準を満たさない（区間が 0 を含む）"
    L += ["## 2. 主の比較：強い足の中で Δrel＝Z(rel ≤ 0.304) − Z(rel > 0.667)", "",
          "| | 浅く越えた（下の3分の1） | 深く越えた（上の3分の1） | 差 | 95% 区間 | 判定 |", "|---|---|---|---|---|---|",
          f"| Z | {pct(r['mT'])}（{r['nT']:,}） | {pct(r['mC'])}（{r['nC']:,}） | {100 * r['d']:+.1f}pt | {ci(r)} | {j} |", ""]

    L += ["## 3. rel の3分位ごと（強い足・弱い足）", "",
          "| 足 | rel | 範囲 | Z | C0 との差 | 95% 区間 | δ̂（A） | 否定の率 | u_H（中央値） | 値幅（中央値） |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    plot = {}
    for nm, G, qq in (("強い", S, qs), ("弱い", W, qw)):
        rngs = [f"〜{qq[0]:.2f}", f"{qq[0]:.2f}〜{qq[1]:.2f}", f"{qq[1]:.2f}〜"]
        plot[nm] = []
        for k, tn in enumerate(("下", "中", "上")):
            g = G[G.tr == k]
            a = contrast(g, C0, f"{nm}足 rel {tn} − C0")
            plot[nm].append(a)
            L.append(f"| {nm} | {tn} | {rngs[k]} | {pct(a['mT'])}（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {ci(a)} | {1.4 * (a['mT'] - 0.5):+.3f} | "
                     f"{pct(g.neg.mean())} | {g.u_H.median():.2f}A | {g.range_b.median():.2f}A |")
        a = contrast(G, C0, f"{nm}足 全体 − C0")
        L.append(f"| {nm} | 全体 | | {pct(a['mT'])}（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {ci(a)} | {1.4 * (a['mT'] - 0.5):+.3f} | "
                 f"{pct(G.neg.mean())} | {G.u_H.median():.2f}A | {G.range_b.median():.2f}A |")

    L += ["", "## 4. 副の比較", "", "| 比較 | 前 | 後 | 差（前 − 後） | 95% 区間 |", "|---|---|---|---|---|"]

    def row(nm, a, b, y=MAIN):
        rr = contrast(a, b, nm, y)
        L.append(f"| {nm} | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | {100 * rr['d']:+.1f}pt | {ci(rr)} |")

    row("弱い足：rel 下 − 上", W[W.tr == 0], W[W.tr == 2])
    qu = np.quantile(S.u_H, [1 / 3, 2 / 3])
    tu = np.searchsorted(qu, S.u_H.values, side="right")
    row(f"強い足：u_H（規模で割らない）下 − 上（境目 {qu[0]:.2f}・{qu[1]:.2f}）", S[tu == 0], S[tu == 2])
    tm, dm = S.T_f.median(), S.D.median()
    for nm, m in ((f"形成 ≤{tm:.0f}本", S.T_f <= tm), (f"形成 >{tm:.0f}本", S.T_f > tm),
                  (f"押し D ≤{dm:.2f}A", S.D <= dm), (f"押し D >{dm:.2f}A", S.D > dm)):
        row(f"強い足・{nm}：rel 下 − 上", S[m & (S.tr == 0)], S[m & (S.tr == 2)])
    for nm, m in [(s, S.sym == s) for s in SYMS] + [(e, S.era == e) for e in ("2015〜2022", "2025〜2026")] + [("NY 12〜17時の確定を除く", S.nyblk == 0)]:
        row(f"強い足・{nm}：rel 下 − 上", S[m & (S.tr == 0)], S[m & (S.tr == 2)])
    for off in (15, 30):
        row(f"強い足・起点 +{off}分：rel 下 − 上", s_lo, s_hi, y=f"z_0.7_120_{off}")

    # 図：強い足・弱い足の rel の3分位ごとの C0 との差
    fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=150)
    xs = np.arange(3)
    for nm, col, mk, dx in (("強い", BLUE, "o", -0.08), ("弱い", ORANGE, "s", 0.08)):
        v = plot[nm]
        ax.errorbar(xs + dx, [100 * a["d"] for a in v], yerr=[[100 * (a["d"] - a["ci95"][0]) for a in v], [100 * (a["ci95"][1] - a["d"]) for a in v]],
                    fmt=mk, color=col, capsize=4, lw=1.5, label=f"{nm}ブレイク足")
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(xs, ["下の3分の1\n（規模に比べ浅く越えた）", "中", "上の3分の1\n（深く越えた）"])
    ax.set_ylabel("Z の C0 との差（pt）")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("EQ の規模に比べた越え × 確定後2時間の偏り（探索期間、95% 区間）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig_relative_overshoot.png")
    plt.close(fig)
    L += ["", "図：`fig_relative_overshoot.png`（強い足・弱い足の rel の3分位ごとの、C0 との差と 95% 区間）。"]

    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    tp = OUT / "trials.csv"
    new = not tp.exists()
    with open(tp, "a", newline="") as fh:
        wr = csv.writer(fh)
        if new:
            wr.writerow(["date", "split", "comparison", "outcome", "nA", "nB", "mean_A", "mean_B", "diff", "lo95", "hi95"])
        for nm, y, rr in trials:
            wr.writerow([dt.date.today().isoformat(), "explore", nm, y, rr["nT"], rr["nC"], f"{rr['mT']:.4f}", f"{rr['mC']:.4f}",
                         f"{rr['d']:.4f}", f"{rr['ci95'][0]:.4f}", f"{rr['ci95'][1]:.4f}"])


if __name__ == "__main__":
    main()
