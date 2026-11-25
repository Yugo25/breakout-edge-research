"""RP-004 段階2の図：点数の5分位ごとの fx_win（95%信頼区間）と、ランダムな値動きの目安。

使い方: python3 studies/04-rp004-break-quality/pipeline/stage2_figure.py   （先に stage2_describe.py）
出力:   studies/04-rp004-break-quality/results/stage2_quintiles.png
"""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib import font_manager  # noqa: E402

from common import RESULTS  # noqa: E402

for f in font_manager.findSystemFonts():
    if "NotoSansCJK" in f or "NotoSansJP" in f:
        font_manager.fontManager.addfont(f)
plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]

q = pd.read_csv(RESULTS / "stage2_quintiles.csv")
fig, ax = plt.subplots(figsize=(7.2, 4.2), dpi=150)
x = q["q"]
ax.bar(x, q["fx_win"] * 100, color="#5B7FB0", width=0.6, zorder=2)
ax.errorbar(x, q["fx_win"] * 100, yerr=[(q["fx_win"] - q["ci_lo"]) * 100, (q["ci_hi"] - q["fx_win"]) * 100],
            fmt="none", ecolor="#333", capsize=4, lw=1, zorder=3)
ax.plot(x, q["rw"] * 100, color="#C0504D", marker="o", lw=1.5, label="ランダムな値動きの目安", zorder=4)
for xi, v, n in zip(x, q["fx_win"], q["n"]):
    ax.text(xi, 8, f"{v:.1%}\n{n}件", ha="center", va="bottom", fontsize=8.5, color="white")
ax.set_xticks(x)
ax.set_xticklabels([f"{i}\n{lo:.2f}〜{hi:.2f}" for i, lo, hi in zip(q["q"], q["score_lo"], q["score_hi"])], fontsize=8.5)
ax.set_xlabel("形の点数の5分位（左ほど続伸する形、右ほど続伸しない形）", fontsize=9.5)
ax.set_ylabel("+1×ATR(形成期間) に先に届いた割合（%）", fontsize=9.5)
ax.set_ylim(0, 60)
ax.grid(axis="y", color="#ddd", zorder=0)
ax.spines[["top", "right"]].set_visible(False)
ax.legend(frameon=False, fontsize=9, loc="upper left")
ax.set_title("第7版のブレイク 1,571件（探索期間）：形の点数と、ブレイク後の伸び", fontsize=10.5)
fig.tight_layout()
fig.savefig(RESULTS / "stage2_quintiles.png")
print(RESULTS / "stage2_quintiles.png")
