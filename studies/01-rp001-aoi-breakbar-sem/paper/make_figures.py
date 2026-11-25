"""論文（studies/01-rp001-aoi-breakbar-sem/paper/paper.md）の図を作る。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/paper/make_figures.py   （先に studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh を実行）
出力:   studies/01-rp001-aoi-breakbar-sem/paper/figures/fig1〜fig7.png

数値はすべて studies/01-rp001-aoi-breakbar-sem/pipeline の出力（studies/01-rp001-aoi-breakbar-sem/results/*.out・*.csv、work/rp001/*.csv）から読む。
チャートの事象は学習用（探索期間の 2015〜2022年）から、説明ページと同じ乱数シードで選ぶ。
"""
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "studies/01-rp001-aoi-breakbar-sem/pipeline"))
import build_overview as bo  # noqa: E402
from common import EVENTS, RESULTS, TABLE, TRAIN_YEARS, WORK  # noqa: E402

from breakout.data import load_bars  # noqa: E402

OUT = Path(__file__).resolve().parent / "figures"
OUT.mkdir(exist_ok=True)

# 配色（validate_palette.js で確認。緑と赤は CVD ΔE 7.9 のため、並べるときは必ず文字ラベルを付ける）
INK, MUTED, GRID, SURF = "#1d2126", "#646a72", "#e3e0d8", "#ffffff"
BLUE, RED, GREEN, GOLD, GRAY = "#3a6fb0", "#c4453a", "#14896a", "#b07a12", "#8a9099"
plt.rcParams.update({
    "font.family": ["Noto Sans CJK JP", "DejaVu Sans"], "font.size": 9, "axes.edgecolor": MUTED,
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
    "axes.spines.right": False, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6,
    "axes.axisbelow": True, "figure.facecolor": SURF, "axes.facecolor": SURF, "savefig.dpi": 220,
    "axes.titlesize": 10, "axes.titleweight": "bold", "axes.titlelocation": "left",
})
NAMES = {"n_react": "反応回数", "dens_rev": "密集度（逆）", "t_reject_close": "手前で確定", "t_dwell_rev": "滞在（逆）",
         "t_wick": "価格帯側ヒゲ", "n_touch": "接触の本数", "bb_body": "BB 実体", "bb_wick_rev": "BB ヒゲ（逆）",
         "bb_pen": "BB 抜け幅"}


def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", facecolor=SURF)
    plt.close(fig)
    print(OUT / name)


def fig1_flow():
    steps = [("段階0", "AOI検出の妥当性", "本人の判定 50/50\n先読みなし 50/50", GREEN, "通過"),
             ("段階1", "記述・ランダム比較", "+1R 40.8%\nランダムと差なし", GREEN, "完了"),
             ("段階2", "測定モデル", "AOI・ブレイク足とも\n潜在変数にならず", RED, "不成立"),
             ("段階4 v0.6", "+1R到達の予測", "9指標で予測は\n改善せず", RED, "関門 ×"),
             ("段階4 v0.7", "伸びの予測", "AOI × ブレイク足 でも\n改善せず", RED, "関門 ×"),
             ("結論", "RP-001 を区切る", "確認期間・保留期間は\n未使用のまま残す", GRAY, "")]
    fig, ax = plt.subplots(figsize=(12.5, 2.4))
    ax.set_axis_off(); ax.set_xlim(0, 6); ax.set_ylim(0, 1)
    for i, (k, t, body, col, tag) in enumerate(steps):
        x = i + 0.06
        ax.add_patch(FancyBboxPatch((x, 0.08), 0.86, 0.84, boxstyle="round,pad=0,rounding_size=0.04",
                                    fc=SURF, ec=GRID, lw=1))
        ax.add_patch(FancyBboxPatch((x, 0.86), 0.86, 0.06, boxstyle="square,pad=0", fc=col, ec="none"))
        ax.text(x + 0.06, 0.76, k, fontsize=8, color=MUTED, va="top")
        ax.text(x + 0.06, 0.64, t, fontsize=9, color=INK, va="top", weight="bold")
        ax.text(x + 0.06, 0.44, body, fontsize=7.8, color=INK, va="top", linespacing=1.5)
        if tag:
            ax.text(x + 0.80, 0.76, tag, fontsize=8, color=col, va="top", ha="right", weight="bold")
        if i < len(steps) - 1:
            ax.annotate("", xy=(i + 1.06, 0.5), xytext=(i + 0.92, 0.5),
                        arrowprops=dict(arrowstyle="->", color=MUTED, lw=1))
    save(fig, "fig1_flow.png")


def candle_panel(ax, it, title):
    n = len(it["t"])
    for i in range(n):
        o, h, l, c = it["o"][i], it["h"][i], it["l"][i], it["c"][i]
        col = GREEN if c >= o else RED
        ax.plot([i, i], [l, h], color=col, lw=0.7)
        ax.add_patch(plt.Rectangle((i - 0.35, min(o, c)), 0.7, max(abs(c - o), 1e-6), color=col))
    b = it["brk"]
    ax.axvspan(b - 0.5, b + 0.5, color=BLUE, alpha=0.12, lw=0)
    ax.axvspan(b + 0.5, n - 0.5, color=BLUE, alpha=0.04, lw=0)
    ax.fill_between([-0.5, b - 0.5], it["zone"][0], it["zone"][1], color=GOLD, alpha=0.3, lw=0)
    for r in it["reacts"]:
        ax.plot(r["i"], r["p"], "o", ms=6, mfc="none", mec=GOLD, mew=1.5)
    lv = it["lv"]
    for k, col, ls, lab in (("tp2", GREEN, "--", "+2R"), ("tp1", GREEN, "--", "+1R"), ("entry", INK, "-", "エントリー"),
                            ("sl", RED, "-", "SL")):
        ax.plot([b - 0.5, n - 0.5], [lv[k], lv[k]], color=col, ls=ls, lw=1.2)
        ax.text(n + 0.3, lv[k], lab, color=col, va="center", fontsize=8)
    ax.set_xlim(-1, n + 6)
    ax.set_title(title)
    f = it["f"]
    ax.text(0.01, 0.97, f"{it['time']} UTC ・ {'買い' if it['dir'] == 'long' else '売り'}\n"
            f"実体 {f['body']:.2f} ATR ・ R {f['risk']:.2f} ATR\n結果：{it['result']}",
            transform=ax.transAxes, va="top", fontsize=8, color=INK,
            bbox=dict(fc=SURF, ec=GRID, boxstyle="round,pad=0.4"))
    ax.set_xticks([0, b, n - 1])
    ax.set_xticklabels([pd.to_datetime(it["t"][i], unit="s").strftime("%m-%d %H:%M") for i in (0, b, n - 1)])
    ax.grid(axis="x", visible=False)


def fig2_events():
    bars = load_bars()
    t = pd.read_csv(TABLE)
    ev = {e["b"]: e for e in json.loads(EVENTS.read_text())["events"]}
    items, _, _ = bo.pick_examples(bars, t, ev)
    small = next(x for x in items if x["group"] == "small" and x["result"].startswith("+"))
    large = next(x for x in items if x["group"] == "large")
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    candle_panel(axes[0], small, "(a) ブレイク足が小さい事象")
    candle_panel(axes[1], large, "(b) ブレイク足が大きい事象")
    fig.text(0.01, -0.02, "金色の帯：AOIの価格帯（○ 反応）。青い帯：ブレイク足とその後20本。線は bid のチャート上で判定される位置。",
             fontsize=8, color=MUTED)
    save(fig, "fig2_events.png")


def fig3_stage1():
    rows = [("+1R到達率（ポイント）", 2.1, -0.8, 4.8), ("Net R（TP 1R）", 0.037, -0.015, 0.087),
            ("Net R（TP 2R）", 0.014, -0.056, 0.080)]
    s1 = (RESULTS / "stage1_summary.out").read_text()
    for name, v, lo, hi in rows[:1]:
        assert f"{v:.1f}%（{lo:.1f}〜{hi:.1f}）" in s1
    assert "+0.037（-0.015〜+0.087）" in s1 and "+0.014（-0.056〜+0.080）" in s1
    fig, axes = plt.subplots(1, 3, figsize=(10, 2.2))
    for ax, (name, v, lo, hi) in zip(axes, rows):
        ax.axvline(0, color=INK, lw=0.8)
        ax.plot([lo, hi], [0, 0], color=BLUE, lw=2)
        ax.plot(v, 0, "o", color=BLUE, ms=8)
        ax.set_yticks([]); ax.set_title(name)
        ax.text(v, 0.25, f"{v:+g}（{lo:+g}〜{hi:+g}）", ha="center", fontsize=8, color=INK)
        ax.set_ylim(-0.5, 0.6)
        span = max(abs(lo), abs(hi)) * 1.4
        ax.set_xlim(-span, span)
    fig.suptitle("AOIのブレイク − 条件をそろえたランダムな足（探索期間 1,675件、95%信頼区間）", x=0.01, ha="left",
                 fontsize=10, weight="bold", y=1.08)
    save(fig, "fig3_stage1.png")


def fig4_corr():
    d2 = pd.read_csv(WORK / "stage2_data.csv")
    keys = list(NAMES)
    c = d2[keys].corr().values
    fig, ax = plt.subplots(figsize=(6.4, 5.4))
    ax.grid(False)
    im = ax.imshow(c, cmap=matplotlib.colors.LinearSegmentedColormap.from_list("div", [RED, "#f2f1ee", BLUE]),
                   vmin=-1, vmax=1)
    for i in range(len(keys)):
        for j in range(len(keys)):
            if i != j:
                ax.text(j, i, f"{c[i, j]:.2f}", ha="center", va="center", fontsize=7.5,
                        color="#ffffff" if abs(c[i, j]) > 0.5 else INK)
    ax.set_xticks(range(len(keys))); ax.set_yticks(range(len(keys)))
    ax.set_xticklabels([NAMES[k] for k in keys], rotation=45, ha="right")
    ax.set_yticklabels([NAMES[k] for k in keys])
    ax.axhline(5.5, color=INK, lw=1); ax.axvline(5.5, color=INK, lw=1)
    cb = fig.colorbar(im, ax=ax, fraction=0.04, pad=0.02)
    cb.outline.set_visible(False)
    ax.set_title(f"指標どうしの相関（ピアソン、探索期間 {len(d2):,}件）")
    save(fig, "fig4_corr.png")


def fig5_quintiles():
    g = bo.parse_gate()
    fig, axes = plt.subplots(3, 3, figsize=(9, 6.6), sharey=True)
    ind = {r["setting"]: r for r in g["ind"]}
    for ax, k in zip(axes.flat, NAMES):
        q = g["quint"][k]
        ax.bar(range(5), q, color=BLUE, width=0.7)
        ax.axhline(40.1, color=INK, ls=":", lw=1)
        ax.set_ylim(20, 52)
        ax.set_xticks(range(5)); ax.set_xticklabels(["弱", "", "", "", "強"])
        r = ind[k]
        ax.set_title(NAMES[k], fontsize=9)
        ax.text(0.98, 0.95, f"OR {r['OR']:.2f}\n強−弱 {r['top_bottom'] * 100:+.1f}pt", transform=ax.transAxes,
                ha="right", va="top", fontsize=7.5, color=INK)
    for ax in axes[:, 0]:
        ax.set_ylabel("+1R到達率（%）")
    fig.suptitle("指標の5分位ごとの +1R到達率（学習用 1,470件。点線は全体 40.1%。OR は共変量で調整した1SDあたり）",
                 x=0.01, ha="left", fontsize=10, weight="bold")
    fig.tight_layout()
    save(fig, "fig5_quintiles.png")


def fig6_gate():
    g = bo.parse_gate()
    out7 = (RESULTS / "stage4_ext.out").read_text()
    block = out7.split("主な分析（")[1].split("モデル")[0]
    yrs7 = [(int(m[0]), float(m[1]), float(m[5])) for m in
            re.findall(r"^(20\d\d)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)$", block, re.M)]
    assert len(yrs7) == 8
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.2))
    panels = [(axes[0], [(y["year"], y["M1"] - y["M0"]) for y in g["years"]], "(a) v0.6：+1R到達（Log Loss の差 M1 − M0）"),
              (axes[1], [(y, m - m0) for y, m0, m in yrs7], "(b) v0.7：伸び（二乗誤差の差 M_int − M0）")]
    for ax, vals, title in panels:
        ys, ds = zip(*vals)
        ax.bar(range(len(ys)), ds, color=[RED if d > 0 else BLUE for d in ds], width=0.7)
        ax.axhline(0, color=INK, lw=0.8)
        ax.set_xticks(range(len(ys))); ax.set_xticklabels(ys)
        ax.set_title(title)
        worse = sum(d > 0 for d in ds)
        ax.set_xlabel(f"評価した年（0より上 ＝ 指標を加えると悪化：{worse}/8年）", fontsize=8, color=INK)
    save(fig, "fig6_gate.png")


def fig7_breakbar():
    t = pd.read_csv(TABLE)
    train = t[(t["split"] == "explore") & t["year"].isin(TRAIN_YEARS)]
    q = pd.qcut(train["bb_body_atr"], 5, labels=False)
    kind = np.where(train["hit1R_035"] == 1, "tp", np.where(train["net_tp1_035"] <= -0.999, "sl", "exp"))
    mix = np.array([[((q == k) & (kind == c)).sum() / (q == k).sum() * 100 for c in ("tp", "sl", "exp")]
                    for k in range(5)])
    risk = [train.loc[q == k, "risk_atr_035"].median() for k in range(5)]
    ext = bo.parse_ext()["quint"]["bb_body"]
    fig, axes = plt.subplots(1, 3, figsize=(11.5, 3.6), gridspec_kw=dict(width_ratios=[1.2, 1.2, 1]))
    ax = axes[0]
    bottom = np.zeros(5)
    for j, (lab, col) in enumerate((("+1R", GREEN), ("SL", RED), ("期限切れ", GRAY))):
        ax.bar(range(5), mix[:, j], bottom=bottom, color=col, width=0.72, edgecolor=SURF, linewidth=1.5, label=lab)
        for k in range(5):
            if mix[k, j] >= 8:
                ax.text(k, bottom[k] + mix[k, j] / 2, f"{mix[k, j]:.0f}", ha="center", va="center", color="#fff", fontsize=8)
        bottom += mix[:, j]
    ax.set_xticks(range(5)); ax.set_xticklabels([f"{['小', '2', '3', '4', '大'][k]}\nR {risk[k]:.2f}" for k in range(5)])
    ax.set_ylabel("%"); ax.set_title("(a) v0.6：+1R・SL・期限切れの内訳")
    ax.legend(loc="upper left", bbox_to_anchor=(1.0, 1.0), frameon=False, fontsize=8)
    ax = axes[1]
    ax.bar(range(5), ext, color=BLUE, width=0.72)
    for k, v in enumerate(ext):
        ax.text(k, v + 1, f"{v:.0f}", ha="center", fontsize=8, color=INK)
    ax.set_ylim(0, 80); ax.set_xticks(range(5)); ax.set_xticklabels(["小", "2", "3", "4", "大"])
    ax.set_ylabel("%"); ax.set_title("(b) v0.7：否定より先に +1×ATR(形成時間)")
    ax = axes[2]
    ax.scatter(train["bb_body_atr"], train["risk_atr_035"], s=4, color=BLUE, alpha=0.35, lw=0)
    lim = float(train["bb_body_atr"].quantile(.99))
    ax.plot([0, lim], [0, lim], color=MUTED, ls="--", lw=0.8)
    ax.set_xlim(0, lim); ax.set_ylim(0, float(train["risk_atr_035"].quantile(.99)))
    r = train[["bb_body_atr", "risk_atr_035"]].corr().iloc[0, 1]
    ax.set_xlabel("ブレイク足の実体（ATR）"); ax.set_ylabel("R（ATR）")
    ax.set_title(f"(c) 実体と R（r = {r:.3f}）")
    fig.text(0.01, -0.03, "(a)(b) は学習用の事象をブレイク足の実体で5等分（記述。共変量で調整していない）。(a) の各段の下は R の中央値（ATR単位）。",
             fontsize=8, color=MUTED)
    fig.tight_layout()
    save(fig, "fig7_breakbar.png")


if __name__ == "__main__":
    fig1_flow(); fig2_events(); fig3_stage1(); fig4_corr(); fig5_quintiles(); fig6_gate(); fig7_breakbar()
