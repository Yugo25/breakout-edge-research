"""1h の確定ブレイクのあと、ブレイク方向に動く「確率」が高いか（探索期間のみ）。

本人の指摘（2026-11-11）：平均は大きな動きに引っぱられるので代表値として適切でない。注目したいのは確率で、
「5分足でブレイク方向に乗るという判断が、方向感として適切か」を知りたい。

物差し（すべて確率。5分足の bid、スプレッドなし）：
  A. 終値の位置：ブレイク足の終値から n 分後の5分足の終値が、ブレイク方向にある確率
  B. 入る時点をずらした先着：確定から6時間以内の各5分足（72本）の終値で、ブレイク方向に入ったとする。
     そこから ±x×ATR のどちらに先に届くか（x＝0.25・0.5、24時間まで。同じ5分足で両方なら除く）。
     事象ごとに「ブレイク方向が先」の割合を出し（0〜1）、それを事象の間で平均する（1件1つの数）
  C. 入る時点をずらした1時間後：同じ各5分足から、1時間後の終値がブレイク方向にある確率
比較の相手は continuation.py と同じ（ランダム：同じ年・時刻・向き、ただの高値のブレイク）。paths.csv.gz の事象をそのまま使う。
区間は日単位のブートストラップ 95%。

使い方: python3 studies/06-aoi-v8-detection/pipeline/continuation_prob.py   （continuation.py の後）
出力:   studies/06-aoi-v8-detection/results/continuation/prob.out、prob.csv.gz、prob.png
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
from exec_5m import M5  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/continuation"
NS = (1, 3, 6, 12, 24, 48, 96, 144, 288)
STARTS = 72                      # 確定から6時間（5分足72本）
LOOK = 288                       # 先着を見るのは24時間まで
XS = (0.25, 0.5)
GR = ("事象", "ランダム", "ただの高値")
lines = []


def say(s=""):
    lines.append(s)
    print(s, flush=True)


def first_dir(H, L_, C, s0, A, x):
    """各開始 s（s0〜s0+STARTS−1）の終値から ±x×A のどちらに先に届くか。+1／−1／nan（同じ足で両方、または届かない）。"""
    s = np.arange(s0, s0 + STARTS)
    off = np.arange(1, LOOK + 1)
    idx = s[:, None] + off[None, :]
    up = H[idx] >= (C[s] + x * A)[:, None]
    dn = L_[idx] <= (C[s] - x * A)[:, None]
    a = np.where(up.any(1), up.argmax(1), 10 ** 6)
    b = np.where(dn.any(1), dn.argmax(1), 10 ** 6)
    out = np.where(a < b, 1.0, np.where(b < a, -1.0, np.nan))
    return out


def main():
    rng = np.random.default_rng(20261110)
    D = pd.read_csv(ROOT / "studies/06-aoi-v8-detection/results/continuation/paths.csv.gz")
    recs = []
    for sym, g in D.groupby("sym"):
        m5 = M5(sym)
        al = {d: m5.al(d) for d in (1, -1)}
        n = len(m5.t)
        for r in g.itertuples():
            H, L_, _, C = al[r.d]
            j0 = int(r.j0)
            if j0 + STARTS + LOOK + 2 >= n:
                continue
            rec = dict(grp=r.grp, sym=sym, b=r.b, d=r.d, date=r.date, year=r.year)
            for x in XS:
                f = first_dir(H, L_, C, j0 - 1, r.atr, x)
                for nm, sl in (("all", slice(None)), ("h1", slice(0, 12)), ("h3", slice(12, 36)), ("h6", slice(36, 72))):
                    v = f[sl]
                    v = v[~np.isnan(v)]                       # 決まらなかった開始点は数えない
                    rec[f"p{x:g}_{nm}"] = float(np.mean(v > 0)) if len(v) else np.nan
            s = np.arange(j0 - 1, j0 - 1 + STARTS)
            rec["up1h"] = float(np.mean(C[s + 12] > C[s]))
            for k in NS:
                rec[f"pos{k}"] = float(C[j0 - 1 + k] > C[j0 - 1])
            recs.append(rec)
    P = pd.DataFrame(recs)
    P.to_csv(OUT / "prob.csv.gz", index=False, float_format="%.4g")

    def table(col, title):
        say(f"- {title}")
        for sym in ("XAUUSD", "EURUSD", None):
            X = P if sym is None else P[P.sym == sym]
            e = X[X.grp == "事象"].dropna(subset=[col])
            lo, hi = LT.boot_ci(e[col], e.date, rng, b=2000)
            s = f"    - {sym or '2銘柄まとめて'}: 事象 {e[col].mean():.1%}（{lo:.1%}〜{hi:.1%}）"
            for g_ in GR[1:]:
                c = X[X.grp == g_].dropna(subset=[col])
                dl, dh = LT.boot_diff(e[col], e.date, c[col], c.date, rng, b=2000)
                s += f"  ｜{g_} {c[col].mean():.1%}、差 {100 * (e[col].mean() - c[col].mean()):+.1f}pt（{100 * dl:+.1f}〜{100 * dh:+.1f}）"
            say(s)

    say("# 1h の確定ブレイクのあと、ブレイク方向に動く確率（探索期間のみ、スプレッドなし）")
    say("件数: " + "  ".join(f"{s}：" + "・".join(f"{g} {int(((P.sym == s) & (P.grp == g)).sum()):,}" for g in GR) for s in ("XAUUSD", "EURUSD")))
    say("偏りがなければ、どれも 50%。区間は日単位のブートストラップ 95%。pt はパーセントポイント。")
    say("\n## A. ブレイク足の終値から n 分後の終値が、ブレイク方向にある確率")
    for k in NS:
        table(f"pos{k}", f"{k * 5}分後" if k < 12 else f"{k // 12}時間後")
    say("\n## B. 確定から6時間以内の各5分足でブレイク方向に入ったとき、±x×ATR でブレイク方向が先に来る確率（事象ごとに平均 → 事象の間で平均）")
    for x in XS:
        table(f"p{x:g}_all", f"±{x:g}ATR、6時間以内のすべての5分足")
        for nm, t in (("h1", "確定から1時間以内"), ("h3", "1〜3時間"), ("h6", "3〜6時間")):
            table(f"p{x:g}_{nm}", f"±{x:g}ATR、{t}に入った場合")
    say("\n## C. 確定から6時間以内の各5分足でブレイク方向に入ったとき、1時間後の終値がブレイク方向にある確率")
    table("up1h", "1時間後")
    say("\n## 年ごと（B の ±0.25ATR、6時間以内。事象／ランダム）")
    for sym in ("XAUUSD", "EURUSD"):
        X = P[P.sym == sym]
        say(f"- {sym}: " + "  ".join(f"{y} {g[g.grp == '事象']['p0.25_all'].mean():.0%}／{g[g.grp == 'ランダム']['p0.25_all'].mean():.0%}"
                                     for y, g in X.groupby("year")))
    say("\n## 事象ごとの分布（B の ±0.25ATR、6時間以内）：ブレイク方向が先に来た割合が 60% 以上・40% 以下の事象の割合")
    for sym in ("XAUUSD", "EURUSD"):
        X = P[P.sym == sym]
        say(f"- {sym}: " + "  ".join(f"{g} 60%以上 {(X[X.grp == g]['p0.25_all'] >= 0.6).mean():.1%}・40%以下 {(X[X.grp == g]['p0.25_all'] <= 0.4).mean():.1%}" for g in GR))
    (OUT / "prob.out").write_text("\n".join(lines) + "\n")
    plot(P, rng)


def plot(P, rng):
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    INK, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#e8e7e3", "#fcfcfb"
    COL = {"事象": "#2a78d6", "ランダム": "#1baf7a", "ただの高値": "#eb6834"}
    LAB = {"事象": "AOI の確定ブレイク（第8.4版）", "ランダム": "ランダムな足（同じ年・時刻・向き）", "ただの高値": "ただの高値のブレイク"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=150, sharey=True, facecolor=SURF)
    xs = np.arange(len(NS))
    for ax, sym in zip(axes, ("XAUUSD", "EURUSD")):
        ax.set_facecolor(SURF)
        for g in COL:
            X = P[(P.sym == sym) & (P.grp == g)]
            m = [X[f"pos{k}"].mean() for k in NS]
            ci = np.array([LT.boot_ci(X[f"pos{k}"], X.date, rng, b=500) for k in NS])
            ax.fill_between(xs, ci[:, 0], ci[:, 1], color=COL[g], alpha=0.12, lw=0)
            ax.plot(xs, m, color=COL[g], lw=2, marker="o", ms=5, mec=SURF, mew=1.2, label=LAB[g])
        ax.axhline(0.5, color=MUTED, lw=0.8)
        ax.set_xticks(xs, [f"{k * 5}分" if k < 12 else f"{k // 12}時間" for k in NS], fontsize=8)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
        ax.set_title(f"{sym}（探索期間）", fontsize=10, color=INK, loc="left")
        ax.grid(axis="y", color=GRID)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.set_xlabel("ブレイク足が閉じてからの時間", fontsize=8.5, color=MUTED)
    axes[0].set_ylabel("終値がブレイク方向にある確率", fontsize=9, color=MUTED)
    axes[0].legend(frameon=False, fontsize=8, loc="lower left", labelcolor=INK)
    fig.suptitle("1h の確定ブレイクのあと、価格がブレイク方向にある確率", fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.005, "5分足の終値がブレイク足の終値よりブレイク方向にある割合。帯は95%区間（日ごとにまとめたブートストラップ）", fontsize=7.5, color=MUTED)
    fig.subplots_adjust(left=0.08, right=0.98, top=0.88, bottom=0.17, wspace=0.05)
    fig.savefig(OUT / "prob.png", facecolor=SURF)


if __name__ == "__main__":
    main()
