"""RP-006 の図：待ち時間（確定からきっかけまで）ごとの Net R（コスト込み）と、入った後の方向の確率（±0.5ATR）。

使い方: python3 studies/08-rp006-entry-timing/pipeline/figure.py（先に analyze.py を実行）
出力:   studies/08-rp006-entry-timing/results/rp006.png
"""
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
INK, MUTED, GRID, BLUE = "#0b0b0b", "#52514e", "#e4e3df", "#2a78d6"
BINS = [(5, 5, "5"), (10, 15, "10–15"), (20, 30, "20–30"), (35, 60, "35–60"), (65, 120, "65–120")]
SEED, B = 20261113, 4000


def boot(df, col, rng):
    g = df.dropna(subset=[col]).groupby("date")[col].agg(["sum", "size"])
    s, c = g["sum"].to_numpy(), g["size"].to_numpy()
    p = rng.integers(0, len(s), (B, len(s)))
    return s.sum() / c.sum(), *np.percentile(s[p].sum(1) / c[p].sum(1), [2.5, 97.5]), int(c.sum())


def main():
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    rng = np.random.default_rng(SEED)
    T = pd.read_csv(ROOT / "studies/08-rp006-entry-timing/results/explore/trades.csv.gz", low_memory=False)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    for ax, col, ref, ttl, yl, fmt in ((axes[0], "net", 0.0, "取引の成績（コスト込み）", "Net R（1取引あたり）", "{:+.2f}"),
                                       (axes[1], "dir0.5", 0.5, "入った後に ±0.5ATR のブレイク方向が先に来た割合", "割合", "{:.0%}")):
        xs = np.arange(len(BINS))
        for i, (a, b, lab) in enumerate(BINS):
            m, lo, hi, n = boot(T[(T.wait >= a) & (T.wait <= b)], col, rng)
            ax.plot([i, i], [lo, hi], color=BLUE, lw=2, solid_capstyle="round")
            ax.plot(i, m, "o", color=BLUE, ms=8, mec="#fcfcfb", mew=2)
            ax.annotate(fmt.format(m), (i, hi), xytext=(0, 5), textcoords="offset points", ha="center", fontsize=8, color=INK)
            ax.annotate(f"{n:,}", (i, lo), xytext=(0, -12), textcoords="offset points", ha="center", fontsize=7, color=MUTED)
        ax.axhline(ref, color=MUTED, lw=1, ls="--")
        ax.axvspan(-0.5, 2.5, color=GRID, alpha=0.45, lw=0)
        y0, y1 = ax.get_ylim()
        ax.set_ylim(y0 - 0.08 * (y1 - y0), y1 + 0.10 * (y1 - y0))
        ax.text(1, ax.get_ylim()[0], "30分以内（本人の規則）", ha="center", va="bottom", fontsize=8, color=MUTED)
        ax.set_xticks(xs, [b[2] for b in BINS])
        ax.set_xlim(-0.5, len(BINS) - 0.5)
        ax.set_xlabel("1h の確定からきっかけまで（分）", color=MUTED, fontsize=9)
        ax.set_ylabel(yl, color=MUTED, fontsize=9)
        ax.set_title(ttl, fontsize=10, color=INK, loc="left", pad=10)
        if col == "dir0.5":
            ax.set_yticks(np.arange(0.35, 0.61, 0.05))
            ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        for s in ("top", "right"):
            ax.spines[s].set_visible(False)
        for s in ("left", "bottom"):
            ax.spines[s].set_color(GRID)
        ax.tick_params(colors=MUTED, labelsize=8)
        ax.grid(axis="y", color=GRID, lw=0.6)
        ax.set_axisbelow(True)
    fig.suptitle("RP-006 探索期間：AOI の確定ブレイク（XAUUSD・EURUSD）、第8.6版の候補の5分足の執行。点＝平均、線＝日単位ブートストラップ 95% 区間、下の数＝取引数",
                 fontsize=8.5, color=MUTED, x=0.01, ha="left")
    fig.tight_layout(rect=(0, 0, 1, 0.95))
    fig.savefig(ROOT / "studies/08-rp006-entry-timing/results/rp006.png", dpi=150, facecolor="#fcfcfb")


if __name__ == "__main__":
    main()
