"""RP-005 の図：群ごとの区切りの平均（ドリフト・拡大）と、評価期間での予測の順位相関。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/figure.py
出力:   studies/07-rp005-post-break-trajectory/results/rp005.png
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from common import RESULTS, TABLE, TRAIN_YEARS, Y_COLS, Z_COLS  # noqa: E402

INK, MUTED, GRID = "#0b0b0b", "#52514e", "#e4e3df"
COL = {"AOI": "#2a78d6", "RND": "#eb6834", "MOM": "#1baf7a"}
LAB = {"AOI": "AOI の確定ブレイク", "RND": "ランダムな足", "MOM": "ただの高値のブレイク"}
MID = np.array([0.5, 1.5, 3, 6, 10, 18])


def main():
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    T = pd.read_csv(TABLE, low_memory=False)
    tr = T["year"].isin(list(TRAIN_YEARS))
    for c in Y_COLS:
        lo, hi = T.loc[tr, c].quantile([0.005, 0.995])
        T[c] = T[c].clip(lo, hi)
    E = pd.read_csv(RESULTS / "stage34_eval.csv")
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), gridspec_kw=dict(width_ratios=[1, 1, 0.9]))
    for ax, cols, ttl, yl in ((axes[0], Y_COLS, "ドリフト：1時間あたりの方向つきの値動き", "ATR / 時間"),
                              (axes[1], Z_COLS, "拡大：時間をそろえた値幅（log）", "log（値幅 ÷ ATR ÷ √時間）")):
        for g in ("RND", "MOM", "AOI"):
            S = T.loc[T["grp"] == g, cols]
            m = S.mean().to_numpy()
            se = S.std().to_numpy() / np.sqrt(len(S))
            ax.fill_between(MID, m - 1.96 * se, m + 1.96 * se, color=COL[g], alpha=0.15, lw=0)
            ax.plot(MID, m, color=COL[g], lw=2, marker="o", ms=5, label=f"{LAB[g]}（{len(S):,}）")
        ax.set_xscale("log")
        ax.set_xticks(MID, ["0–1", "1–2", "2–4", "4–8", "8–12", "12–24"], fontsize=8)
        ax.minorticks_off()
        if cols == Y_COLS:
            ax.axhline(0, color=MUTED, lw=0.8)
        ax.set_title(ttl, fontsize=10, color=INK, loc="left")
        ax.set_xlabel("ブレイク足が閉じてからの時間帯（時間）", fontsize=8.5, color=MUTED)
        ax.set_ylabel(yl, fontsize=8.5, color=MUTED)
    axes[0].legend(frameon=False, fontsize=8, loc="lower right", labelcolor=INK)
    # 評価期間の順位相関
    ax = axes[2]
    models = ["CTX", "CTX+BAR", "CTX+AOI", "FULL"]
    names = ["文脈", "文脈＋ブレイク足", "文脈＋AOI", "すべて"]
    for k, (out, off, lab) in enumerate((("drift", -0.18, "ドリフト ×\n24時間後の値動き"),
                                         ("expansion", 0.18, "拡大 ×\n24時間の値幅"))):
        s = E[(E["outcome"] == out) & (E["stat"] == "spearman")].set_index("model").loc[models]
        y = np.arange(len(models)) + off
        c = ["#2a78d6", "#eb6834"][k]
        ax.errorbar(s["est"], y, xerr=[s["est"] - s["lo"], s["hi"] - s["est"]], fmt="o", color=c, ms=6,
                    elinewidth=2, capsize=0, label=lab)
    ax.axvline(0, color=MUTED, lw=0.8)
    ax.set_yticks(range(len(models)), names, fontsize=8.5)
    ax.invert_yaxis()
    ax.set_title("評価期間の予測（順位相関、359件）", fontsize=10, color=INK, loc="left")
    ax.set_xlabel("予測と実現の順位相関（95% 区間）", fontsize=8.5, color=MUTED)
    ax.set_xlim(-0.16, 0.70)
    ax.legend(frameon=False, fontsize=8, loc="center right", labelcolor=INK, handlelength=1)
    for a in axes:
        a.grid(True, color=GRID, lw=0.6)
        a.set_axisbelow(True)
        for sp in ("top", "right"):
            a.spines[sp].set_visible(False)
        for sp in ("left", "bottom"):
            a.spines[sp].set_color(GRID)
        a.tick_params(colors=MUTED, labelsize=8)
    fig.suptitle("RP-005：ブレイク後の値動きの軌道（XAUUSD・EURUSD、探索期間）", fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.005, "左・中：区切りごとの平均と 95% 区間（ドリフトは 0.5%・99.5% 点で丸めた値）。右：学習 2015〜2022年の"
             "条件つき LGM で、評価期間（2025-01〜2026-04、2026-09〜）の水準を予測", fontsize=7.5, color=MUTED)
    fig.tight_layout(rect=(0, 0.03, 1, 0.95))
    fig.savefig(RESULTS / "rp005.png", dpi=150)


if __name__ == "__main__":
    main()
