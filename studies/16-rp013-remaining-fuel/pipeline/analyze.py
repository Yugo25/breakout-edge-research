"""RP-013 の集計（計画 §5）。work/rp013/features.csv.gz（T）と work/rp011/z_<sym>.csv.gz（C0）を読む。
区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261209。RP-010 の boot_diff）。
出力：studies/16-rp013-remaining-fuel/results/summary.md・fig_overshoot.png・trials.csv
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
CUTS = np.array([0.53998, 0.9354, 1.39936, 2.1356])    # RP-010 の実体の層の境目
MAIN = "z_0.7_120_0"
OUT = ROOT / "studies/16-rp013-remaining-fuel/results"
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
    T = add_week(pd.read_csv(gzip.open(ROOT / "work/rp013/features.csv.gz")))
    Z = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp011/z_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    C0 = add_week(Z[Z.r6 == 0].copy())
    rng = np.random.default_rng(20261209)
    trials = []

    def contrast(lo, hi, name, y=MAIN, cuts=None):
        r = boot_diff(lo, hi, y, rng, cuts)
        trials.append((name, y, r))
        return r

    q = np.quantile(T.u_H, [1 / 3, 2 / 3])
    T["tH"] = np.searchsorted(q, T.u_H.values, side="right")
    lo, mid, hi = (T[T.tH == k] for k in range(3))
    TZ = T[T[MAIN].notna()]

    L = ["# RP-013 の結果：確定の時点で線の外の注文がどれだけ残っているか（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/16-rp013-remaining-fuel/plan.md`（結果を見る前にコミット、`c2f2275`）。",
         "期間：探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy）、SPXUSD（HistData）。スプレッドは含めない。",
         "Z：確定直後の1分足の始値から120分以内に、抜けた向きに +0.7A と −0.7A のどちらが先か（RP-011 と同じ）。偏りがなければ 50%。",
         "δ̂＝2·0.7·(Z − 0.5)（ATR 単位）。区間：銘柄×週のブロック・ブートストラップ（2,000回）。", "",
         "## 1. 事象と u_H の分布", "",
         f"T＝{len(T):,}件（XAUUSD {int((T.sym == 'XAUUSD').sum()):,}・EURUSD {int((T.sym == 'EURUSD').sum()):,}・S&P {int((T.sym == 'SPXUSD').sum()):,}）。"
         f"Z が決まるのは {len(TZ):,}件。",
         f"u_H（高値が線を越えた幅÷A）：中央値 {T.u_H.median():.2f}、25〜75% {T.u_H.quantile(.25):.2f}〜{T.u_H.quantile(.75):.2f}。"
         f"3分位の境目 {q[0]:.3f}・{q[1]:.3f}。",
         f"u_C（終値）：中央値 {T.u_C.median():.2f}。ブレイク足の値幅：中央値 {T.range_b.median():.2f}A。", ""]

    # 2. 主の比較
    r = contrast(lo, hi, "主 Δu＝u_H 下 − 上")
    if r["ci95"][0] > 0:
        j = "**基準を満たす**（下の3分の1が上より高い）"
    elif r["ci95"][1] < 0:
        j = "区間は 0 を含まないが、向きが逆（深く越えたほうが高い）"
    else:
        j = "基準を満たさない（区間が 0 を含む）"
    L += ["## 2. 主の比較：Δu＝Z(u_H の下の3分の1) − Z(上の3分の1)", "",
          "| | 下（わずかに越えた） | 上（大きく越えた） | 差 | 95% 区間 | 判定 |", "|---|---|---|---|---|---|",
          f"| Z | {pct(r['mT'])}（{r['nT']:,}） | {pct(r['mC'])}（{r['nC']:,}） | {100 * r['d']:+.1f}pt | {ci(r)} | {j} |", ""]
    rb = contrast(lo, hi, "副 Δu 実体の層をそろえる", cuts=CUTS)
    L += [f"副：実体（x_body）の層をそろえた Δu＝{100 * rb['d']:+.1f}pt（{ci(rb)}）。", ""]

    # 3. 3分位ごと
    L += ["## 3. u_H の3分位ごと", "",
          "| u_H | 範囲 | Z | C0 との差 | 95% 区間 | δ̂（A） | 否定の率 | ブレイク足の値幅（中央値） | 線を越えてからの分数（中央値） |",
          "|---|---|---|---|---|---|---|---|---|"]
    rngs = [f"〜{q[0]:.2f}", f"{q[0]:.2f}〜{q[1]:.2f}", f"{q[1]:.2f}〜"]
    tert = []
    for k, (nm, g) in enumerate(zip(("下", "中", "上"), (lo, mid, hi))):
        a = contrast(g, C0, f"u_H {nm} − C0")
        tert.append(a)
        L.append(f"| {nm} | {rngs[k]} | {pct(a['mT'])}（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {ci(a)} | {1.4 * (a['mT'] - 0.5):+.3f} | "
                 f"{pct(g.neg.mean())} | {g.range_b.median():.2f}A | {g.m_b.median():.0f}分 |")
    aT = contrast(T, C0, "T 全体 − C0")
    L += [f"| 全体 | | {pct(aT['mT'])}（{aT['nT']:,}） | {100 * aT['d']:+.1f}pt | {ci(aT)} | {1.4 * (aT['mT'] - 0.5):+.3f} | {pct(T.neg.mean())} | "
          f"{T.range_b.median():.2f}A | {T.m_b.median():.0f}分 |", ""]

    # 4. 他の量
    L += ["## 4. ほかの量（副。同じ形の比較）", "",
          "| 量 | 比べ方 | 前 | 後 | 差（前 − 後） | 95% 区間 |", "|---|---|---|---|---|---|"]

    def tert_split(col, rev=False):
        qq = np.quantile(T[col].dropna(), [1 / 3, 2 / 3])
        g = np.searchsorted(qq, T[col].values, side="right")
        a, c = T[(g == 0) & T[col].notna()], T[(g == 2) & T[col].notna()]
        return (c, a, qq) if rev else (a, c, qq)

    specs = [("u_C（終値の越え）", "u_C", False, "下の3分の1 − 上"),
             ("B1（ヒゲの上端からの越え）", "b1", False, "下の3分の1 − 上"),
             ("m_b（線を越えてからの分数）", "m_b", False, "下（終わり際に越えた）− 上（早く越えた）")]
    for nm, col, rev, how in specs:
        a, c, qq = tert_split(col, rev)
        rr = contrast(a, c, f"{nm} {how}")
        L.append(f"| {nm} | {how}（境目 {qq[0]:.2f}・{qq[1]:.2f}） | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | "
                 f"{100 * rr['d']:+.1f}pt | {ci(rr)} |")
    for w in ("r25", "r50"):
        a, c = T[T[w] > 0], T[T[w] == 0]
        rr = contrast(a, c, f"B2 {w} 残りあり − 使い切り")
        L.append(f"| B2 帯 {int(w[1:]) / 100:.2f}A | 残りあり（r>0）− 使い切り（r=0） | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | "
                 f"{100 * rr['d']:+.1f}pt | {ci(rr)} |")
        a2 = T[T[w] > 0.5]
        if len(a2[a2[MAIN].notna()]) > 30:
            rr2 = contrast(a2, c, f"B2 {w} r>0.5 − 使い切り")
            L.append(f"| B2 帯 {int(w[1:]) / 100:.2f}A | r>0.5 − 使い切り | {pct(rr2['mT'])}（{rr2['nT']:,}） | {pct(rr2['mC'])}（{rr2['nC']:,}） | "
                     f"{100 * rr2['d']:+.1f}pt | {ci(rr2)} |")
    a, c = T[T.b3 > 0], T[T.b3 <= 0]
    rr = contrast(a, c, "B3 次の山に届いていない − 届いた")
    L.append(f"| B3 次の山 | 届いていない − 届いた | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | {100 * rr['d']:+.1f}pt | {ci(rr)} |")
    nn = T[T.b3.isna()]
    rr = contrast(nn, C0, "B3 山なし − C0")
    L.append(f"| B3 次の山 | 山なし − C0 | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])} | {100 * rr['d']:+.1f}pt | {ci(rr)} |")

    # 5. u_H × m_b
    L += ["", "## 5. u_H と m_b の組み合わせ（それぞれ中央値で分ける）", "",
          "| | 終わり際に越えた（m_b 小） | 早く越えた（m_b 大） |", "|---|---|---|"]
    mh, mm = T.u_H.median(), T.m_b.median()
    cells = {}
    for a_nm, am in (("わずか（u_H 小）", T.u_H <= mh), ("大きく（u_H 大）", T.u_H > mh)):
        row = []
        for b_nm, bm in (("late", T.m_b <= mm), ("early", T.m_b > mm)):
            g = T[am & bm]
            rr = contrast(g, C0, f"u_H {a_nm} × m_b {b_nm} − C0")
            cells[(a_nm, b_nm)] = g
            row.append(f"{pct(rr['mT'])}（{rr['nT']:,}、C0 との差 {100 * rr['d']:+.1f}pt、{ci(rr)}）")
        L.append(f"| {a_nm} | {row[0]} | {row[1]} |")

    # 6. 銘柄・期間・起点
    L += ["", "## 6. 主の比較（Δu）を分けたもの", "", "| 区分 | 下 | 上 | 差 | 95% 区間 |", "|---|---|---|---|---|"]
    for nm, msk in [(s, T.sym == s) for s in SYMS] + [(e, T.era == e) for e in ("2015〜2022", "2025〜2026")] + [("NY 12〜17時の確定を除く", T.nyblk == 0)]:
        rr = contrast(T[msk & (T.tH == 0)], T[msk & (T.tH == 2)], f"Δu {nm}")
        L.append(f"| {nm} | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | {100 * rr['d']:+.1f}pt | {ci(rr)} |")
    for off in (15, 30):
        y = f"z_0.7_120_{off}"
        rr = contrast(lo, hi, f"Δu 起点 +{off}分", y=y)
        L.append(f"| 起点 +{off}分 | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | {100 * rr['d']:+.1f}pt | {ci(rr)} |")

    # 図：u_H・u_C の3分位ごとの C0 との差
    fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=150)
    xs = np.arange(3)
    vals = [(a["d"], a["ci95"]) for a in tert]
    ax.errorbar(xs - 0.08, [100 * v[0] for v in vals], yerr=[[100 * (v[0] - v[1][0]) for v in vals], [100 * (v[1][1] - v[0]) for v in vals]],
                fmt="o", color=BLUE, capsize=4, lw=1.5, label="u_H（高値の越え）")
    qc = np.quantile(T.u_C, [1 / 3, 2 / 3])
    gc = np.searchsorted(qc, T.u_C.values, side="right")
    vc = [boot_diff(T[gc == k], C0, MAIN, rng) for k in range(3)]
    ax.errorbar(xs + 0.08, [100 * v["d"] for v in vc], yerr=[[100 * (v["d"] - v["ci95"][0]) for v in vc], [100 * (v["ci95"][1] - v["d"]) for v in vc]],
                fmt="s", color=ORANGE, capsize=4, lw=1.5, label="u_C（終値の越え）")
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(xs, ["下の3分の1\n（わずかに越えた）", "中", "上の3分の1\n（大きく越えた）"])
    ax.set_ylabel("Z の C0 との差（pt）")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper right")
    ax.set_title("線をどれだけ越えて確定したか × 確定後2時間の偏り（探索期間、95% 区間）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig_overshoot.png")
    plt.close(fig)
    L += ["", "図：`fig_overshoot.png`（3分位ごとの、C0 との差と 95% 区間）。"]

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
