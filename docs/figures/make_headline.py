import sys, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
out = sys.argv[1]
BLUE, ORANGE, INK, INK2, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10.5, "axes.edgecolor": GRID,
                     "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK})
fig, axes = plt.subplots(1, 2, figsize=(11, 3.7), dpi=160)
panels = [
  ("A pre-registered test erased the bias",
   "Break-direction hit rate minus non-break bars (percentage points)",
   [("Exploration data\n3,189 breaks", 2.5, 0.4, 4.5, BLUE),
    ("Confirmation 2023–24\n580 breaks, tested once", -3.7, -7.9, 0.7, ORANGE)],
   "{:+.1f} pt"),
  ("The best signal is smaller than the spread",
   "Mean result per trade (R), 612 trades, exploration data",
   [("Before spread", 0.126, 0.047, 0.199, BLUE),
    ("After spread", -0.071, -0.144, 0.001, ORANGE)],
   "{:+.3f} R"),
]
for ax, (title, xlabel, rows, fmt) in zip(axes, panels):
    ys = [1, 0]
    for y, (lab, m, lo, hi, c) in zip(ys, rows):
        ax.plot([lo, hi], [y, y], color=c, lw=2, solid_capstyle="round", zorder=2)
        ax.scatter([m], [y], s=70, color=c, edgecolor="white", linewidth=2, zorder=3)
        ax.annotate(fmt.format(m), (m, y), xytext=(0, 10), textcoords="offset points",
                    ha="center", color=INK, fontsize=10)
    ax.axvline(0, color=INK2, lw=1, zorder=1)
    ax.set_yticks(ys, [r[0] for r in rows]); ax.set_ylim(-0.6, 1.6)
    ax.grid(axis="x", color=GRID, lw=0.8); ax.set_axisbelow(True)
    for s in ("top", "right", "left"): ax.spines[s].set_visible(False)
    ax.tick_params(axis="y", length=0)
    ax.set_xlabel(xlabel, fontsize=9.5)
    ax.set_title(title, loc="left", fontsize=11.5, color=INK, pad=10)
fig.text(0.01, 0.005, "Dots: estimates. Lines: 95% intervals from block bootstrap (left, exploration: pre-specified 97.5% interval).\nXAUUSD, EURUSD and S&P 500 in both panels. Sources: studies 13 (RP-010) and 18 (RP-015).",
         fontsize=8, color=INK2)
fig.tight_layout(rect=(0, 0.09, 1, 1))
fig.savefig(out, facecolor="white")
