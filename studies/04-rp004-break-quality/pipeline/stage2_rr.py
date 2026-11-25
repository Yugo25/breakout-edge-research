"""RP-004 §5.2：SL をブレイク足の外に置いた R の成果（+1R・+1.5R・+5R、24本）を、形の点数ごとに記述する（探索的）。

使い方: python3 studies/04-rp004-break-quality/pipeline/stage2_rr.py   （先に build_table.py）
出力:   studies/04-rp004-break-quality/results/stage2_rr.out、stage2_rr.csv、stage2_rr.png
"""
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from common import EXT_HORIZON, RESULTS, SEED, WORK  # noqa: E402

from breakout.data import load_bars  # noqa: E402
from breakout.outcomes import hit_kr  # noqa: E402

plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
SPREAD, MULTS, B = 0.35, (1.0, 1.5, 5.0), 2000
rng = np.random.default_rng(SEED)
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def slope_ci(d, y, cols):
    def fit(dd):
        return sm.Logit(dd[y], sm.add_constant(dd[cols], has_constant="add")).fit(disp=0).params[cols[0]]
    est = fit(d)
    groups = [g.index.to_numpy() for _, g in d.groupby("date")]
    bs = []
    for _ in range(B):
        idx = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        try:
            bs.append(fit(d.loc[idx]))
        except Exception:
            pass
    lo, hi = np.percentile(bs, [2.5, 97.5])
    return est, lo, hi


def main():
    bars = load_bars()
    t = pd.read_csv(WORK / "table.csv")
    for k in MULTS:
        r = [hit_kr(bars, int(b), 1 if dr == "long" else -1, a, SPREAD, k, horizon=EXT_HORIZON) for b, dr, a in zip(t["b"], t["dir"], t["atr"])]
        t[f"hit_{k:g}"] = [x["hit"] for x in r]
        t[f"net_{k:g}"] = [x["net"] for x in r]
        t[f"res_{k:g}"] = [x["resolved"] for x in r]
        t["risk_atr"] = [x["risk_atr"] for x in r]
        R = t["risk_atr"] * t["atr"]
        t[f"rw_{k:g}"] = (R - SPREAD) / ((k + 1) * R)
    t["lscore"] = np.log(t["score"] / (1 - t["score"]))
    t["lrisk"] = np.log(t["risk_atr"])
    t["q"] = pd.qcut(t["score"], 5, labels=[1, 2, 3, 4, 5]).astype(int)
    say(f"RP-004 §5.2（探索的）：探索期間の第7版の事象 {len(t)}件。SL はブレイク足の外（スプレッド + 0.05ATR）、観測 {EXT_HORIZON}本")
    say(f"R ÷ ATR の中央値 {t['risk_atr'].median():.2f}。点数の5分位ごとの R ÷ ATR の中央値: "
        + "、".join(f"{q} {g['risk_atr'].median():.2f}" for q, g in t.groupby("q")))
    rows = []
    for k in MULTS:
        h, n_, rw = f"hit_{k:g}", f"net_{k:g}", f"rw_{k:g}"
        say()
        say(f"## +{k:g}R（全体：到達 {t[h].mean():.1%}、ランダムな目安 {t[rw].mean():.1%}、Net R 平均 {t[n_].mean():+.3f}、決着した割合 {t[f'res_{k:g}'].mean():.0%}）")
        for q, g in t.groupby("q"):
            lo, hi = wilson(int(g[h].sum()), len(g))
            rows.append(dict(k=k, q=q, n=len(g), hit=g[h].mean(), ci_lo=lo, ci_hi=hi, rw=g[rw].mean(), net=g[n_].mean()))
            say(f"  5分位 {q}（{len(g)}件）: 到達 {g[h].mean():.1%}（{lo:.1%}〜{hi:.1%}）  目安 {g[rw].mean():.1%}  "
                f"差 {g[h].mean() - g[rw].mean():+.1%}  Net R {g[n_].mean():+.3f}")
        e1 = slope_ci(t, h, ["lscore"])
        e2 = slope_ci(t, h, ["lscore", "lrisk"])
        say(f"  logit(点数) の傾き {e1[0]:+.3f}（{e1[1]:+.3f}〜{e1[2]:+.3f}）、log(R/ATR) を入れると {e2[0]:+.3f}（{e2[1]:+.3f}〜{e2[2]:+.3f}）")
    q = pd.DataFrame(rows)
    q.to_csv(RESULTS / "stage2_rr.csv", index=False, float_format="%.6g")
    (RESULTS / "stage2_rr.out").write_text("\n".join(lines) + "\n")

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.8), dpi=150, sharey=False)
    for ax, k in zip(axes, MULTS):
        g = q[q["k"] == k]
        ax.bar(g["q"], g["hit"] * 100, color="#5B7FB0", width=0.6, zorder=2)
        ax.errorbar(g["q"], g["hit"] * 100, yerr=[(g["hit"] - g["ci_lo"]) * 100, (g["ci_hi"] - g["hit"]) * 100],
                    fmt="none", ecolor="#333", capsize=3, lw=1, zorder=3)
        ax.plot(g["q"], g["rw"] * 100, color="#C0504D", marker="o", lw=1.5, label="ランダムな目安", zorder=4)
        for xi, v, nr, hi in zip(g["q"], g["hit"], g["net"], g["ci_hi"]):
            if v * 100 >= 15:
                ax.text(xi, 1, f"{v:.0%}\n{nr:+.2f}R", ha="center", va="bottom", fontsize=7.5, color="white")
            else:
                ax.text(xi, hi * 100 + 1.5, f"{v:.0%}\n{nr:+.2f}R", ha="center", va="bottom", fontsize=7.5, color="#333")
        ax.set_title(f"+{k:g}R に SL より先に届いた割合", fontsize=10)
        ax.set_xticks(g["q"])
        ax.set_xlabel("形の点数の5分位（右ほど続伸しない形）", fontsize=8.5)
        ax.grid(axis="y", color="#ddd", zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_ylim(0, 60)
    axes[0].set_ylabel("%", fontsize=9)
    axes[0].legend(frameon=False, fontsize=8, loc="upper left")
    fig.suptitle(f"SL：ブレイク足の外、観測{EXT_HORIZON}本（探索期間 {len(t):,}件）。棒の中は到達率と Net R の平均", fontsize=10)
    fig.tight_layout()
    fig.savefig(RESULTS / "stage2_rr.png")


if __name__ == "__main__":
    main()
