"""level_test.py の結果の図：線に届いた時点から測った成果と、終値でブレイクが確定した足の終値から測った成果。

使い方: python3 studies/06-aoi-v8-detection/pipeline/level_test_plot.py   （level_test.py を XAUUSD・EURUSD で実行した後）
出力:   studies/06-aoi-v8-detection/results/level_test/line_vs_close.png
"""
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402

GROUPS = (("AOI", "AOI の線（第8.4版）", "#2a78d6"), ("C1 ただの高値", "ただの高値（直近24本）", "#eb6834"),
          ("C2 任意の価格", "任意の価格", "#1baf7a"))
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e8e7e3", "#fcfcfb"


def main():
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    rng = np.random.default_rng(LT.SEED)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150, sharey=True, facecolor=SURFACE)
    for ax, (sym, tag) in zip(axes, (("XAUUSD", ""), ("EURUSD", "_eurusd"))):
        D = pd.read_csv(LT.ROOT / f"studies/06-aoi-v8-detection/results/level_test{tag}/tests.csv")
        ax.set_facecolor(SURFACE)
        for j, (key, col, sub) in enumerate((("br", None, "線に届いた時点から\n（線 ± 1ATR）"),
                                             ("go", "brk", "終値でブレイクが確定した\n足の終値から（終値 ± 1ATR）"))):
            for i, (g, label, color) in enumerate(GROUPS):
                x = D[D.grp == g]
                if col:
                    x = x[x[col] == 1]
                m = x[key].mean()
                lo, hi = LT.boot_ci(x[key], x["date"], rng)
                pos = j + (i - 1) * 0.26
                ax.bar(pos, m, width=0.22, color=color, label=label if j == 0 else None, zorder=3)
                ax.plot([pos, pos], [lo, hi], color=INK, lw=1, zorder=4)
                ax.text(pos, (hi if m >= 0 else lo) + (0.012 if m >= 0 else -0.012), f"{m:+.2f}", ha="center",
                        va="bottom" if m >= 0 else "top", fontsize=8, color=INK)
            ax.text(j, -0.215, sub, ha="center", va="top", fontsize=8.5, color=MUTED)
        ax.axhline(0, color=MUTED, lw=0.8, zorder=2)
        ax.set_xticks([])
        ax.set_xlim(-0.6, 1.6)
        ax.set_ylim(-0.2, 0.22)
        ax.set_title(f"{sym} 1h（探索期間）", fontsize=10, color=INK, loc="left")
        ax.grid(axis="y", color=GRID, zorder=0)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
    axes[0].set_ylabel("平均の損益（ATR、スプレッドなし）", fontsize=9, color=MUTED)
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper right", labelcolor=INK)
    fig.suptitle("線に届いた時点には偏りがあり、終値で確定した後にはない", fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.005, "縦の線は95%区間（日ごとにまとめたブートストラップ）", fontsize=7.5, color=MUTED)
    fig.subplots_adjust(left=0.07, right=0.99, top=0.86, bottom=0.2, wspace=0.05)
    fig.savefig(LT.ROOT / "studies/06-aoi-v8-detection/results/level_test/line_vs_close.png", facecolor=SURFACE)


if __name__ == "__main__":
    main()
