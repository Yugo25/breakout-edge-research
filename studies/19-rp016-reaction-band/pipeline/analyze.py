"""RP-016 の集計（計画 §5）。work/rp016/features.csv.gz（T）と work/rp011/z_<sym>.csv.gz（C0）を読む。
区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261209。RP-010 の boot_diff）。
出力：studies/19-rp016-reaction-band/results/summary.md・fig_reaction_volume.png・trials.csv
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
VSYMS = ["XAUUSD", "EURUSD"]
MAIN = "z_0.7_120_0"
# 計画 §3（成果を見ずに計算した境目）
Q = dict(V_R=(4.799, 7.430), n_R=(5.0, 7.0), vint=(0.883, 1.093), u_W=(0.382, 1.125))
Q_UW3 = (0.364, 1.100)
Q_WEAK = (5.582, 8.134)
MED = dict(V_R=5.944, u_W=0.742)
OUT = ROOT / "studies/19-rp016-reaction-band/results"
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


def terc(x, q):
    return np.searchsorted(np.asarray(q, float), np.asarray(x, float), side="left")   # 下：≤q0、中：q0<x≤q1、上：>q1


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Noto Sans CJK JP", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": INK2,
                         "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
                         "axes.spines.top": False, "axes.spines.right": False})
    T = add_week(pd.read_csv(gzip.open(ROOT / "work/rp016/features.csv.gz")))
    Z = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp011/z_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    C0 = add_week(Z[Z.r6 == 0].copy())
    C0v = C0[C0.sym.isin(VSYMS)]
    rng = np.random.default_rng(20261209)
    trials = []

    def contrast(a, b, name, y=MAIN):
        r = boot_diff(a, b, y, rng)
        trials.append((name, y, r))
        return r

    S3 = T[T.strong == 1].copy()
    S = S3[S3.V_R.notna()].copy()
    Wk = T[(T.strong == 0) & T.V_R.notna()].copy()
    assert len(S) == 1259, len(S)
    for c, q in Q.items():
        S["t_" + c] = terc(S[c], q)
    Wk["t_V_R"] = terc(Wk.V_R, Q_WEAK)
    lo, mid, hi = (S[S.t_V_R == k] for k in range(3))

    L = ["# RP-016 の結果：線での反応に入った注文の量は、ブレイク後の伸びを分けるか（探索期間）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/19-rp016-reaction-band/plan.md`（結果を見る前にコミット、`abdf734`）。",
         "期間：探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy。出来高を使う）。SPXUSD（HistData）は出来高がないので u_W だけ。スプレッドは含めない。",
         "Z：確定直後の1分足の始値から120分以内に、抜けた向きに +0.7A と −0.7A のどちらが先か（RP-011 と同じ）。偏りがなければ 50%。",
         "V_R＝反応の足（s1〜b−1 で線の帯に届いた足）の、時間帯の差を除いた出来高の合計（ふだんの 1h 足 何本ぶん）。強い足＝実体 ≥0.9354A かつ 実体÷値幅 ≥0.5。", "",
         "## 1. 事象", "",
         f"T＝{len(T):,}件。XAUUSD・EURUSD の強い足で出来高のあるもの {len(S):,}件（Z が決まる {int(S[MAIN].notna().sum()):,}件）、弱い足 {len(Wk):,}件。",
         f"強い足の V_R：中央値 {S.V_R.median():.2f}、n_R 中央値 {S.n_R.median():.0f}本、帯の幅 w_R 中央値 {S.w_R.median():.2f}A、u_W 中央値 {S.u_W.median():.2f}A（帯の中で止まった u_W ≤ 0 は {pct((S.u_W <= 0).mean())}）。", ""]

    r = contrast(hi, lo, "主 ΔV 強い足 V_R 上 − 下")
    if r["ci95"][0] > 0:
        j = "**基準を満たす**（反応の出来高が多い3分の1が高い）"
    elif r["ci95"][1] < 0:
        j = "区間は 0 を含まないが、向きが逆（出来高が少ないほうが高い）"
    else:
        j = "基準を満たさない（区間が 0 を含む）"
    L += ["## 2. 主の比較：強い足の中で ΔV＝Z(V_R > 7.430) − Z(V_R ≤ 4.799)", "",
          "| | 出来高が多い（上の3分の1） | 少ない（下の3分の1） | 差 | 95% 区間 | 判定 |", "|---|---|---|---|---|---|",
          f"| Z | {pct(r['mT'])}（{r['nT']:,}） | {pct(r['mC'])}（{r['nC']:,}） | {100 * r['d']:+.1f}pt | {ci(r)} | {j} |", ""]

    L += ["## 3. V_R の3分位ごと（強い足・弱い足）", "",
          "| 足 | V_R | 範囲 | Z | C0 との差 | 95% 区間 | δ̂（A） | 否定の率 | n_R（中央値） | u_W（中央値） |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    plot = {}
    for nm, G, qq in (("強い", S, Q["V_R"]), ("弱い", Wk, Q_WEAK)):
        rngs = [f"〜{qq[0]:.2f}", f"{qq[0]:.2f}〜{qq[1]:.2f}", f"{qq[1]:.2f}〜"]
        plot[nm] = []
        for k, tn in enumerate(("下", "中", "上")):
            g = G[G.t_V_R == k]
            a = contrast(g, C0v, f"{nm}足 V_R {tn} − C0")
            plot[nm].append(a)
            L.append(f"| {nm} | {tn} | {rngs[k]} | {pct(a['mT'])}（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {ci(a)} | {1.4 * (a['mT'] - 0.5):+.3f} | "
                     f"{pct(g.neg.mean())} | {g.n_R.median():.0f} | {g.u_W.median():.2f}A |")
        a = contrast(G, C0v, f"{nm}足 全体 − C0")
        L.append(f"| {nm} | 全体 | | {pct(a['mT'])}（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {ci(a)} | {1.4 * (a['mT'] - 0.5):+.3f} | "
                 f"{pct(G.neg.mean())} | {G.n_R.median():.0f} | {G.u_W.median():.2f}A |")

    L += ["", "## 4. 副の比較", "", "| 比較 | 前 | 後 | 差（前 − 後） | 95% 区間 |", "|---|---|---|---|---|"]

    def row(nm, a, b, y=MAIN):
        rr = contrast(a, b, nm, y)
        L.append(f"| {nm} | {pct(rr['mT'])}（{rr['nT']:,}） | {pct(rr['mC'])}（{rr['nC']:,}） | {100 * rr['d']:+.1f}pt | {ci(rr)} |")

    row("弱い足：V_R 上 − 下", Wk[Wk.t_V_R == 2], Wk[Wk.t_V_R == 0])
    row("強い足：n_R（反応の回数）上 − 下", S[S.t_n_R == 2], S[S.t_n_R == 0])
    row("強い足：vint（1本あたりの濃さ）上 − 下", S[S.t_vint == 2], S[S.t_vint == 0])
    row("強い足：u_W 下（帯の中・わずか）− 上（大きく越えた）", S[S.t_u_W == 0], S[S.t_u_W == 2])
    t3 = terc(S3.u_W, Q_UW3)
    row("強い足・3銘柄：u_W 下 − 上", S3[t3 == 0], S3[t3 == 2])
    row("強い足：u_W ≤ 0（帯の中で止まった）− u_W > 0", S[S.u_W <= 0], S[S.u_W > 0])
    many, left = S.V_R > MED["V_R"], S.u_W <= MED["u_W"]
    row("強い足：V_R 多い・u_W 小さい − 少ない・大きい", S[many & left], S[~many & ~left])
    row("強い足：V_R 多い・u_W 小さい − ほかの3区分", S[many & left], S[~(many & left)])
    sh = S[S.rel <= 0.304]
    row(f"強い足・RP-014 の浅い（rel ≤ 0.304）：V_R 中央値の上 − 下", sh[sh.V_R > MED["V_R"]], sh[sh.V_R <= MED["V_R"]])
    for nm, m in [(s, S.sym == s) for s in VSYMS] + [(e, S.era == e) for e in ("2015〜2022", "2025〜2026")] + [("NY 12〜17時の確定を除く", S.nyblk == 0)]:
        row(f"強い足・{nm}：V_R 上 − 下", S[m & (S.t_V_R == 2)], S[m & (S.t_V_R == 0)])
    for off in (15, 30):
        row(f"強い足・起点 +{off}分：V_R 上 − 下", hi, lo, y=f"z_0.7_120_{off}")

    # 4区分の表
    L += ["", "### V_R × u_W の4区分（強い足）", "", "| | u_W ≤ 0.742（帯が残っている側） | u_W > 0.742（使い切った側） |", "|---|---|---|"]
    for nm, m in (("V_R > 5.944（多い）", many), ("V_R ≤ 5.944（少ない）", ~many)):
        cells = []
        for mm in (left, ~left):
            g = S[m & mm]
            z = g[MAIN].dropna()
            cells.append(f"{pct(z.mean())}（{len(z):,}）")
        L.append(f"| {nm} | {cells[0]} | {cells[1]} |")

    fig, ax = plt.subplots(figsize=(8.6, 3.6), dpi=150)
    xs = np.arange(3)
    for nm, col, mk, dx in (("強い", BLUE, "o", -0.08), ("弱い", ORANGE, "s", 0.08)):
        v = plot[nm]
        ax.errorbar(xs + dx, [100 * a["d"] for a in v], yerr=[[100 * (a["d"] - a["ci95"][0]) for a in v], [100 * (a["ci95"][1] - a["d"]) for a in v]],
                    fmt=mk, color=col, capsize=4, lw=1.5, label=f"{nm}ブレイク足")
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(xs, ["下の3分の1\n（反応の出来高が少ない）", "中", "上の3分の1\n（多い）"])
    ax.set_ylabel("Z の C0 との差（pt）")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    ax.set_title("反応に入った出来高 × 確定後2時間の偏り（XAUUSD・EURUSD、探索期間、95% 区間）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / "fig_reaction_volume.png")
    plt.close(fig)
    L += ["", "図：`fig_reaction_volume.png`（強い足・弱い足の V_R の3分位ごとの、C0 との差と 95% 区間）。"]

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
