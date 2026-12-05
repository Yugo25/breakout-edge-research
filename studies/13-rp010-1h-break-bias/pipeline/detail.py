"""RP-010 の詳しい分析（確認期間の検定のあとに行った記述。どれも判定には使わない）。

探索期間と確認期間の R6 の確定ブレイクを並べ、検出の中身と、偏りがどこで・いつ出ているかを調べる。
保留期間・前向き期間の成果は計算しない（run.py の出力にある足だけを使う）。

出力（studies/13-rp010-1h-break-bias/results/）
  events.csv        R6 の確定ブレイク1件ずつの特徴と成果（探索＋確認）
  detail.md         検出の一覧・年ごと・閾値ごと・向き・時間帯・特徴の層ごとの表
  fig_yearly.png    年ごとの差（T − C0）と 95% 区間
  fig_path.png      ブレイク後の平均の動き（÷A、24本）
  fig_threshold.png ±kA のどちらが先か（k＝0.5〜2）
"""
import datetime as dt
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import boot_diff  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars  # noqa: E402
from run import HZ, first_hit  # noqa: E402

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
OUT = ROOT / "studies/13-rp010-1h-break-bias/results"
SEED = 20261207
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
BLUE, ORANGE = "#257de0", "#f47230"          # 系列1・系列2（dataviz の既定の並び）


def load_split(split):
    sfx = "" if split == "explore" else "_" + split
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp010/bars_{s}{sfx}.csv.gz")) for s in SYMS], ignore_index=True)
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["year"] = ts.dt.year
    d["hour"] = ts.dt.hour
    d["split"] = split
    return d


def symbol_arrays(sym):
    bars = load_bars(h1_path(sym))
    O, H, L, C = (np.array([b[k] for b in bars], float) for k in "ohlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]
    ev, _ = RB.detect(bars)
    return bars, O, H, L, C, A, ev


def event_table(d):
    """R6 の確定ブレイクの特徴（d に入っている足・向きだけ）。"""
    keep = set(zip(d.sym, d.b, d.dir))
    rows = []
    paths = {}
    for sym in SYMS:
        bars, O, H, L, C, A, ev = symbol_arrays(sym)
        medA = pd.Series(A).rolling(500, min_periods=100).median().shift(1).values
        for e in ev:
            dd = 1 if e["dir"] == "long" else -1
            b = e["b"]
            if (sym, b, dd) not in keep:
                continue
            a = A[b]
            lo = L[e["s1"]:e["s2"] + 1].min() if dd == 1 else H[e["s1"]:e["s2"] + 1].max()
            rows.append(dict(sym=sym, b=b, dir=dd, line=e["L"], beyond=dd * (C[b] - e["L"]) / a,
                             span=b - e["s1"], age=b - e["s2"], gap12=e["s2"] - e["s1"],
                             pull=dd * (e["L"] - lo) / a, width=dd * (e["L"] - e["bot"]) / a,
                             rng=(H[b] - L[b]) / a, vol=a / medA[b] if medA[b] > 0 else np.nan,
                             trend20=int(dd * (C[b] - C[b - 480]) > 0) if b >= 480 else np.nan, gapopen=int(e["gap"])))
            paths[(sym, b, dd)] = dd * (C[b:b + HZ + 1] - C[b]) / a
    return pd.DataFrame(rows), paths


def threshold_rows(d):
    """±kA のどちらが先か（k＝0.5・1・1.5・2）を T と C0 で。"""
    out = []
    for sym in SYMS:
        bars, O, H, L, C, A, ev = symbol_arrays(sym)
        g = d[d.sym == sym]
        for k in (0.5, 1.0, 1.5, 2.0):
            for dd in (1, -1):
                y = first_hit(H, L, C, A, dd, k, k)
                gg = g[g.dir == dd]
                out.append(pd.DataFrame(dict(sym=sym, split=gg.split.values, k=k, r6=gg.r6.values, week=gg.week.values, y=y[gg.b.values])))
    return pd.concat(out, ignore_index=True)


def tbl(head, rows):
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in rows]


def pct(x):
    return "" if pd.isna(x) else f"{100 * x:.1f}%"


def main():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": ["Noto Sans CJK JP", "DejaVu Sans"], "font.size": 10, "axes.edgecolor": INK2, "axes.labelcolor": INK2, "xtick.color": INK2,
                         "ytick.color": INK2, "axes.spines.top": False, "axes.spines.right": False})
    rng = np.random.default_rng(SEED)
    d = pd.concat([load_split("explore"), load_split("confirm")], ignore_index=True)
    ev, paths = event_table(d)
    T = d[d.r6 == 1].merge(ev, on=["sym", "b", "dir"], how="left")
    T.drop(columns=["r6", "v17", "week"]).to_csv(OUT / "events.csv", index=False, float_format="%.4f")
    L = ["# RP-010 の詳しい分析（確認期間の検定のあとの記述。判定には使わない）", "",
         f"作成：{dt.date.today().isoformat()}。探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）と確認期間（2023〜2024、XAUUSD は 2023-04 から）。"
         "保留期間・前向き期間は含まない。Y1 は +1A が −1A より先か（偏りがなければ 50%）。区間は週ブロック・ブートストラップ。", ""]

    # 1. 検出の一覧
    L += ["## 1. 検出の一覧（R6 の確定ブレイク）", "", "### 1.1 件数（年 × 銘柄、買い／売り）", ""]
    yrs = sorted(T.year.unique())
    rows = []
    for y in yrs:
        g = T[T.year == y]
        rows.append([y, "確認" if y in (2023, 2024) else "探索"] + [f"{int(((g.sym == s) & (g.dir == 1)).sum())}／{int(((g.sym == s) & (g.dir == -1)).sum())}" for s in SYMS] + [len(g)])
    rows.append(["合計", ""] + [f"{int(((T.sym == s) & (T.dir == 1)).sum())}／{int(((T.sym == s) & (T.dir == -1)).sum())}" for s in SYMS] + [len(T)])
    L += tbl(["年", "期間", "XAUUSD", "EURUSD", "SPXUSD", "計"], rows)
    L += ["", "### 1.2 線とブレイクの形（中央値〔25〜75%〕）", ""]
    feats = [("span", "1つ目のスイングからブレイクまで（本）"), ("gap12", "2つのスイングの間（本）"), ("age", "2つ目のスイングからブレイクまで（本）"),
             ("pull", "2つのスイングの間の押しの深さ（÷A）"), ("width", "束の幅（線−束の下端、÷A）"), ("beyond", "終値が線を越えた幅（÷A）"),
             ("x_body", "ブレイク足の実体（向きをそろえ ÷A）"), ("rng", "ブレイク足の値幅（÷A）"), ("vol", "ボラティリティ（A ÷ 手前500本の A の中央値）")]
    q = lambda x: f"{x.median():.2f}〔{x.quantile(.25):.2f}〜{x.quantile(.75):.2f}〕"  # noqa: E731
    L += tbl(["特徴"] + SYMS + ["探索（3銘柄）", "確認（3銘柄）"],
             [[lab] + [q(T[T.sym == s][f]) for s in SYMS] + [q(T[T.split == "explore"][f]), q(T[T.split == "confirm"][f])] for f, lab in feats])
    hrs = T.groupby(pd.cut(T.hour, [-1, 6, 11, 16, 23], labels=["0〜6時", "7〜11時", "12〜16時", "17〜23時"]), observed=False).size()
    L += ["", "確定の時刻（UTC）：" + "、".join(f"{k} {v}件" for k, v in hrs.items()) + "。窓（始値が線を越えて始まった）："
          + f"{int(T.gapopen.sum())}件（{100 * T.gapopen.mean():.1f}%）。"]

    # 2. 期間 × 銘柄
    L += ["", "## 2. 期間 × 銘柄（Y1、T − C0）", ""]
    rows = []
    for sp in ("explore", "confirm"):
        for s in SYMS + ["合計"]:
            m = (d.split == sp) & ((d.sym == s) | (s == "合計"))
            r = boot_diff(d[m & (d.r6 == 1)], d[m & (d.r6 == 0)], "y1", rng, nb=2000)
            rows.append(["探索" if sp == "explore" else "確認", s, f"{r['nT']:,}", pct(r["mT"]), pct(r["mC"]), f"{100 * r['d']:+.1f}pt",
                         f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}"])
    L += tbl(["期間", "銘柄", "T（件）", "T の Y1", "C0 の Y1", "差", "95% 区間"], rows)

    # 3. 年ごと
    L += ["", "## 3. 年ごと（3銘柄合計、Y1、T − C0）", ""]
    yr = []
    for y in yrs:
        m = d.year == y
        r = boot_diff(d[m & (d.r6 == 1)], d[m & (d.r6 == 0)], "y1", rng, nb=1000)
        yr.append((y, r))
    L += tbl(["年", "期間", "T（件）", "T の Y1", "差", "95% 区間"],
             [[y, "確認" if y in (2023, 2024) else "探索", r["nT"], pct(r["mT"]), f"{100 * r['d']:+.1f}pt",
               f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}"] for y, r in yr])
    pos = sum(r["d"] > 0 for y, r in yr)
    L += ["", f"差がプラスの年：{pos}／{len(yr)}。"]
    fig, ax = plt.subplots(figsize=(7.5, 4.0), dpi=150)
    for i, (y, r) in enumerate(yr):
        c = ORANGE if y in (2023, 2024) else BLUE
        ax.plot([i, i], [100 * r["ci95"][0], 100 * r["ci95"][1]], color=c, lw=2, solid_capstyle="round")
        ax.plot(i, 100 * r["d"], "o", color=c, ms=7, mec="white", mew=2)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(range(len(yr)), [str(y) for y, _ in yr])
    ax.set_ylabel("差（pt）：T − C0")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.plot([], [], "o", color=BLUE, label="探索期間")
    ax.plot([], [], "o", color=ORANGE, label="確認期間")
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    ax.set_title("年ごとの偏り：+1ATR が −1ATR より先に来る割合の差（3銘柄合計、95% 区間）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_yearly.png")
    plt.close(fig)

    # 4. 平均の動き
    L += ["", "## 4. ブレイク後の平均の動き（d·(C_{b+k} − C_b)÷A）", ""]
    fig, ax = plt.subplots(figsize=(7.5, 3.6), dpi=150)
    rows = []
    for sp, c, lab in (("explore", BLUE, "探索期間"), ("confirm", ORANGE, "確認期間")):
        g = T[T.split == sp]
        P = np.array([paths[(s, b, k)] for s, b, k in zip(g.sym, g.b, g.dir) if len(paths[(s, b, k)]) == HZ + 1])
        wk = g.week.values[:len(P)]
        u, inv = np.unique(wk, return_inverse=True)
        S = np.zeros((len(u), HZ + 1))
        np.add.at(S, inv, P)
        n = np.bincount(inv)
        pick = rng.integers(0, len(u), (1000, len(u)))
        bs = S[pick].sum(1) / n[pick].sum(1)[:, None]
        mu, lo, hi = P.mean(0), np.percentile(bs, 2.5, 0), np.percentile(bs, 97.5, 0)
        ax.fill_between(range(HZ + 1), lo, hi, color=c, alpha=0.15, lw=0)
        ax.plot(range(HZ + 1), mu, color=c, lw=2, label=f"{lab}（{len(P):,}件）")
        rows += [[lab, k, f"{mu[k]:+.3f}", f"{lo[k]:+.3f}〜{hi[k]:+.3f}"] for k in (1, 3, 6, 12, 24)]
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xlabel("ブレイク足のあとの本数（1h）")
    ax.set_ylabel("抜けた向きの動き（÷ATR）")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper left")
    ax.set_title("R6 のブレイク後の平均の動き（帯は 95% 区間。偏りがなければ 0）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_path.png")
    plt.close(fig)
    L += tbl(["期間", "本数", "平均（÷A）", "95% 区間"], rows)
    L += ["", "対照（ブレイクのないすべての足×両方の向き）の平均は、定義上どの本数でもほぼ 0。"]

    # 5. 閾値ごと
    L += ["", "## 5. 閾値を変える：+kA が −kA より先（T − C0）", ""]
    th = threshold_rows(d)
    rows, plot = [], {}
    for sp in ("explore", "confirm"):
        for k in (0.5, 1.0, 1.5, 2.0):
            g = th[(th.split == sp) & (th.k == k)]
            r = boot_diff(g[g.r6 == 1], g[g.r6 == 0], "y", rng, nb=1000)
            plot[(sp, k)] = r
            rows.append(["探索" if sp == "explore" else "確認", k, f"{r['nT']:,}", pct(r["mT"]), pct(r["mC"]), f"{100 * r['d']:+.1f}pt",
                         f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}"])
    L += tbl(["期間", "k", "T（件）", "T", "C0", "差", "95% 区間"], rows)
    fig, ax = plt.subplots(figsize=(7.5, 3.8), dpi=150)
    for j, (sp, c, lab) in enumerate((("explore", BLUE, "探索期間"), ("confirm", ORANGE, "確認期間"))):
        xs = np.arange(4) + (j - 0.5) * 0.18
        for x, k in zip(xs, (0.5, 1.0, 1.5, 2.0)):
            r = plot[(sp, k)]
            ax.plot([x, x], [100 * r["ci95"][0], 100 * r["ci95"][1]], color=c, lw=2, solid_capstyle="round")
            ax.plot(x, 100 * r["d"], "o", color=c, ms=7, mec="white", mew=2)
        ax.plot([], [], "o", color=c, label=lab)
    ax.axhline(0, color=INK2, lw=1)
    ax.set_xticks(range(4), ["±0.5ATR", "±1ATR", "±1.5ATR", "±2ATR"])
    ax.set_ylabel("差（pt）：T − C0")
    ax.grid(axis="y", color=GRID, lw=0.8)
    ax.set_axisbelow(True)
    ax.legend(frameon=False, loc="upper center", bbox_to_anchor=(0.5, -0.12), ncol=2)
    ax.set_title("閾値ごとの偏り：+k が −k より先に来る割合の差（95% 区間）", fontsize=10, color=INK, loc="left")
    fig.tight_layout()
    fig.savefig(OUT / "fig_threshold.png")
    plt.close(fig)

    # 6. 向き・時間帯・特徴の層
    L += ["", "## 6. どんなブレイクで偏るか（T の Y1。探索と確認を並べる。多くの区切りを見ているので、偶然の差が混ざる）", ""]
    Ty = T[T.y1.notna()]
    rows = []

    def add(name, lab, m):
        e_, c_ = Ty[m & (Ty.split == "explore")].y1, Ty[m & (Ty.split == "confirm")].y1
        rows.append([name, lab, f"{len(e_):,}", pct(e_.mean()), f"{len(c_):,}", pct(c_.mean())])

    add("向き", "買い", Ty.dir == 1)
    add("向き", "売り", Ty.dir == -1)
    for lab, (a, b) in (("0〜6時", (0, 6)), ("7〜11時", (7, 11)), ("12〜16時", (12, 16)), ("17〜23時", (17, 23))):
        add("確定の時刻（UTC）", lab, Ty.hour.between(a, b))
    add("20日の流れ", "同じ向き", Ty.trend20 == 1)
    add("20日の流れ", "逆向き", Ty.trend20 == 0)
    tert = {}
    for f, lab in feats:
        cuts = Ty[Ty.split == "explore"][f].quantile([1 / 3, 2 / 3]).values      # 区切りは探索期間の三分位
        tert[f] = cuts
        for i, (nm, m) in enumerate((("下", Ty[f] <= cuts[0]), ("中", (Ty[f] > cuts[0]) & (Ty[f] <= cuts[1])), ("上", Ty[f] > cuts[1]))):
            add(lab, f"{nm}（{'≤' + format(cuts[0], '.2f') if i == 0 else (format(cuts[0], '.2f') + '〜' + format(cuts[1], '.2f') if i == 1 else '>' + format(cuts[1], '.2f'))}）", m)
    add("押しの深さ（RP-008 の S1）", "≥2.5A", Ty.pull >= 2.5)
    add("押しの深さ（RP-008 の S1）", "<2.5A", Ty.pull < 2.5)
    L += tbl(["区切り", "層", "探索：件数", "探索：Y1", "確認：件数", "確認：Y1"], rows)
    both = [r for r in rows if r[3] and r[5] and float(r[3][:-1]) >= 52 and float(r[5][:-1]) >= 52]
    L += ["", "探索・確認の両方で Y1 が 52% 以上の層：" + ("、".join(f"{r[0]}・{r[1]}（{r[3]}／{r[5]}）" for r in both) if both else "なし") + "。"]
    (OUT / "detail.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
