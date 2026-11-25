"""図：(A) 進行方向の髭と勝率、(B) 5分足の確認の有無と1件あたりの R。

使い方: python3 studies/05-trade-journal/pipeline/figure.py   （先に journal_trades.py、mech_5m.py、xau_shape.py）
出力:   studies/05-trade-journal/results/figure.png
"""
import math

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from common import RESULTS  # noqa: E402

plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
BLUE, ORANGE, AQUA = "#2a78d6", "#eb6834", "#1baf7a"
INK, MUTED = "#0b0b0b", "#52514e"


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return p, p - (c - h), (c + h) - p


def main():
    j = pd.read_csv(RESULTS / "journal_features.csv")
    m = pd.read_csv(RESULTS / "mech_5m.csv")
    x = pd.read_csv(RESULTS / "xau_shape.csv")
    j["ok"] = j["win"]
    m = m[m["base"].notna()].copy()
    m["ok"] = (m["base"] > 0).astype(int)
    x["ok"] = x["hit"]
    sets = [("実トレード\n勝ち（結果>0）", j), ("17銘柄・4週間\n+1R（5分足で判定）", m), ("XAUUSD・2015〜2026\n+1R（1h、スプレッド込み）", x)]

    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 4.8), gridspec_kw=dict(width_ratios=[1.3, 1]))
    w = 0.36
    for i, (name, d) in enumerate(sets):
        for k, (lab, f, col) in enumerate((("髭 < 25%", d["wick_dir"] < 0.25, BLUE), ("髭 ≥ 25%", d["wick_dir"] >= 0.25, ORANGE))):
            s = d[f]
            p, lo, hi = wilson(int(s["ok"].sum()), len(s))
            xpos = i + (k - 0.5) * w
            a1.bar(xpos, p, w - 0.03, color=col, label=lab if i == 0 else None)
            a1.errorbar(xpos, p, yerr=[[lo], [hi]], color=MUTED, lw=1, capsize=3)
            a1.text(xpos, p + hi + 0.02, f"{p:.0%}\n{int(s['ok'].sum())}/{len(s)}", ha="center", va="bottom", fontsize=8.5, color=INK)
    a1.set_xticks(range(3), [s[0] for s in sets], fontsize=9)
    a1.set_ylim(0, 1)
    a1.set_ylabel("割合（縦線は95%信頼区間）")
    a1.set_title("(A) ブレイク足の進行方向の髭（足の値幅に占める割合）", fontsize=11, loc="left")
    a1.legend(frameon=False, loc="upper right", fontsize=9)

    js = j[j["triggered"].notna()]
    groups = [("実トレード（5分足あり）", js), ("17銘柄・4週間（機械）", m.assign())]
    m_all = pd.read_csv(RESULTS / "mech_5m.csv")
    groups[1] = ("17銘柄・4週間（機械）", m_all)
    w = 0.26
    for i, (name, d) in enumerate(groups):
        for k, (key, lab, col) in enumerate((("base", "ブレイク足の終値で入る", BLUE), ("confirm", "5分足の終値が極値を越えて入る", ORANGE),
                                              ("limit", "確認のあと終値まで戻ったら（指値）", AQUA))):
            v = d[key].dropna()
            r = v.mean()
            xpos = i + (k - 1) * w
            a2.bar(xpos, r, w - 0.03, color=col, label=lab if i == 0 else None)
            a2.text(xpos, r + (0.01 if r >= 0 else -0.01), f"{r:+.2f}R\n({len(v)}件)", ha="center",
                    va="bottom" if r >= 0 else "top", fontsize=8.5, color=INK)
    a2.axhline(0, color=MUTED, lw=0.8)
    a2.set_xticks(range(2), [g[0] for g in groups], fontsize=9)
    a2.set_ylim(-0.25, 0.4)
    a2.set_ylabel("1件あたりの損益（R、TP=1R、スプレッドなし）")
    a2.set_title("(B) 5分足の確認エントリー", fontsize=11, loc="left")
    a2.legend(frameon=False, loc="upper right", fontsize=8.5)
    for ax in (a1, a2):
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", color="#e6e5e0", lw=0.6)
        ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(RESULTS / "figure.png", dpi=150)


if __name__ == "__main__":
    main()
