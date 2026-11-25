"""exec_5m.py の結果を、XAUUSD と EURUSD で突き合わせる（探索的な記述、探索期間のみ）。

1つの銘柄で良く見えた形は、試した数が多いので偶然でも出る。ここでは、2つの銘柄の両方で同じ向きに出るものだけを拾う。
  1. 主な数字を2銘柄まとめて（「5分足の終値が線の上」で入る形：枠、持ち時間ごと、比較の相手との差）
  2. SL・TP の形の順位は、2銘柄で一致するか
  3. 線の性質・届く前の様子：2銘柄の両方で同じ向きの特徴量
  4. スプレッドがいくらなら残るか
  5. 図：線に届いたあとの道筋

使い方: python3 studies/06-aoi-v8-detection/pipeline/exec_5m_focus.py   （exec_5m.py を XAUUSD・EURUSD で実行した後）
出力:   studies/06-aoi-v8-detection/results/exec_5m/focus.out、focus_features.csv、path_after_touch.png
"""
import sys
from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from scipy import stats

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import exec_5m as E  # noqa: E402
import level_test as LT  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/exec_5m"
SYMS = (("XAUUSD", "", 0.35, 1.0, "ドル"), ("EURUSD", "_eurusd", 0.00008, 1e4, "pips"))
GROUPS = (("AOI", "AOI の線（第8.4版）", "#2a78d6"), ("C1 ただの高値", "ただの高値（直近24本）", "#eb6834"),
          ("C2 任意の価格", "任意の価格", "#1baf7a"))
INK, MUTED, GRID, SURFACE = "#0b0b0b", "#52514e", "#e8e7e3", "#fcfcfb"
FEATS = ["dep_last", "pokes", "since_last", "points", "rebounds", "formation", "amp", "gap_m", "rise_1h", "rise_3h", "rng_1h", "rng_3h",
         "near_3h", "vol5", "higher_low", "up_bars_1h", "first5", "first5_rng", "e5_wait", "e5_dist", "minute"]
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def main():
    rng = np.random.default_rng(LT.SEED)
    T = {s: pd.read_csv(ROOT / f"studies/06-aoi-v8-detection/results/exec_5m{tag}/touches.csv.gz").assign(sym=s) for s, tag, *_ in SYMS}
    ALL = pd.concat(T.values(), ignore_index=True)
    say("# 5分足を執行足にした検証：XAUUSD と EURUSD の突き合わせ（探索期間のみ）")

    say()
    say("## 1. 「5分足の終値が線の上」で入る形（線に届いたあと、最初に終値が線の上で確定した5分足の終値で入る。スプレッドなし、ATR 単位）")
    for nm, D in list(T.items()) + [("2銘柄まとめて", ALL)]:
        a, c1, c2 = (D[D.grp == g] for g, _, _ in GROUPS)
        lo, hi = E.ci(a["e5_br0"], a["date"], rng, b=2000)
        l1, h1 = E.dci(a["e5_br0"], a["date"], c1["e5_br0"], c1["date"], rng, b=2000)
        l2, h2 = E.dci(a["e5_br0"], a["date"], c2["e5_br0"], c2["date"], rng, b=2000)
        ln, hn = E.ci(a["e5_br1"], a["date"], rng, b=2000)
        say(f"- {nm}: {int(a.e5_br0.notna().sum()):,}件  ±1ATR の枠 {E.fmt(a.e5_br0.mean(), lo, hi)}  ただの高値との差 {E.fmt(a.e5_br0.mean() - c1.e5_br0.mean(), l1, h1)}  "
            f"任意の価格との差 {E.fmt(a.e5_br0.mean() - c2.e5_br0.mean(), l2, h2)}  コスト込み {E.fmt(a.e5_br1.mean(), ln, hn)}")
    say("### 持ち時間ごと（入ってから mn 分後の終値で出る。スプレッドなし。±5ATR で丸めた平均）")
    for nm, D in list(T.items()) + [("2銘柄まとめて", ALL)]:
        a, c2 = D[D.grp == "AOI"], D[D.grp == "C2 任意の価格"]
        s = []
        for mn in E.HOLD_MIN:
            x, y = a[f"e5_ret_{mn}"].clip(-5, 5), c2[f"e5_ret_{mn}"].clip(-5, 5)
            lo, hi = E.ci(x, a["date"], rng)
            s.append(f"{mn}分 {E.fmt(x.mean(), lo, hi)}［任意の価格 {y.mean():+.3f}］")
        say(f"- {nm}: " + "  ".join(s))
    say("### 年ごと（AOI、±1ATR の枠、スプレッドなし。件数）")
    for nm, D in T.items():
        a = D[D.grp == "AOI"]
        say(f"- {nm}: " + "  ".join(f"{y} {x.e5_br0.mean():+.2f}（{int(x.e5_br0.notna().sum())}）" for y, x in a.groupby("year")))
    a = ALL[ALL.grp == "AOI"]
    yr = a.groupby(["sym", "year"]).e5_br0.mean()
    say(f"- 銘柄×年の {len(yr)}区分のうち、正は {int((yr > 0).sum())}。件数は1銘柄あたり年に約 "
        f"{a.groupby(['sym', 'year']).e5_br0.count().mean():.0f}件")
    say("### 向き")
    for nm, D in T.items():
        a = D[D.grp == "AOI"]
        say(f"- {nm}: " + "  ".join(f"{'買い' if d == 1 else '売り'} {x.e5_br0.mean():+.3f}（{int(x.e5_br0.notna().sum())}）" for d, x in a.groupby("d")))

    say()
    say("## 2. SL・TP の形の順位は、2銘柄で一致するか（コスト込みの Net R）")
    for kind, nm in (("touch", "A. 線に届いた足"), ("break", "B. 終値で確定したブレイク")):
        gx = pd.read_csv(OUT / f"grid_{kind}.csv")
        ge = pd.read_csv(ROOT / f"studies/06-aoi-v8-detection/results/exec_5m_eurusd/grid_{kind}.csv")
        m = gx.merge(ge, on=["trigger", "struct"], suffixes=("_x", "_e"))
        rho = stats.spearmanr(m.net_x, m.net_e)[0]
        both = m[(m.net_x > 0) & (m.net_e > 0)]
        sig = m[(m.lo_x > 0) & (m.lo_e > 0)]
        say(f"- {nm}: 共通の形 {len(m)}通り。順位相関 {rho:+.2f}。両方で Net R が正 {len(both)}通り（{len(both) / len(m):.0%}）、"
            f"両方で区間の下限が0より上 {len(sig)}通り。XAUUSD の上位20通りの EURUSD での平均 {m.nlargest(20, 'net_x').net_e.mean():+.3f}、"
            f"EURUSD の上位20通りの XAUUSD での平均 {m.nlargest(20, 'net_e').net_x.mean():+.3f}")
        m["net_min"] = m[["net_x", "net_e"]].min(axis=1)
        for _, b in m.nlargest(6, "net_min").iterrows():
            say(f"    - {b.trigger}｜{b.struct}: XAUUSD {E.fmt(b.net_x, b.lo_x, b.hi_x)}（前半 {b.net_first_x:+.2f}／後半 {b.net_second_x:+.2f}）  "
                f"EURUSD {E.fmt(b.net_e, b.lo_e, b.hi_e)}（前半 {b.net_first_e:+.2f}／後半 {b.net_second_e:+.2f}）")
        tg = m.groupby("trigger", sort=False)[["net_x", "net_e", "net0_x", "net0_e"]].mean()
        say("    - きっかけごとの平均（XAUUSD／EURUSD、かっこ内はスプレッドなし）: " + "  ".join(
            f"{k} {r.net_x:+.2f}／{r.net_e:+.2f}（{r.net0_x:+.2f}／{r.net0_e:+.2f}）" for k, r in tg.iterrows()))

    say()
    say("## 3. 線の性質・届く前の様子（AOI。「5分足の終値が線の上」から ±1ATR の枠。下位3分の1 と 上位3分の1 の差）")
    say("区切りは銘柄ごと。まとめた差の区間は日単位のブートストラップ。p は銘柄ごとの順位相関を合わせたもの（Stouffer）、q は BH 補正。")
    A = ALL[ALL.grp == "AOI"].copy()
    rows = []
    for f in FEATS:
        z, ds, parts = [], [], []
        for s in T:
            x = A[A.sym == s][[f, "e5_br0", "date"]].dropna()
            if len(x) < 200 or x[f].nunique() < 4:
                continue
            rho, p = stats.spearmanr(x[f], x["e5_br0"])
            z.append(np.sign(rho) * stats.norm.isf(p / 2))
            q1, q2 = x[f].quantile([1 / 3, 2 / 3])
            parts.append(x.assign(bin=np.where(x[f] <= q1, 0, np.where(x[f] > q2, 2, 1))))
            ds.append(parts[-1].loc[parts[-1].bin == 2, "e5_br0"].mean() - parts[-1].loc[parts[-1].bin == 0, "e5_br0"].mean())
        if len(z) < 2:
            continue
        P_ = pd.concat(parts)
        hi3, lo3 = P_[P_.bin == 2], P_[P_.bin == 0]
        lo, hi = E.dci(hi3["e5_br0"], hi3["date"], lo3["e5_br0"], lo3["date"], rng, b=2000)
        zz = sum(z) / np.sqrt(len(z))
        rows.append(dict(feature=f, diff_xau=ds[0], diff_eur=ds[1], low=lo3.e5_br0.mean(), high=hi3.e5_br0.mean(),
                         diff=hi3.e5_br0.mean() - lo3.e5_br0.mean(), lo=lo, hi=hi, p=2 * stats.norm.sf(abs(zz)), same=np.sign(ds[0]) == np.sign(ds[1])))
    F = pd.DataFrame(rows)
    F["q"] = E.bh(F["p"])
    F.to_csv(OUT / "focus_features.csv", index=False, float_format="%.5g")
    for _, r in F.sort_values("p").iterrows():
        say(f"- {r.feature}: XAUUSD {r.diff_xau:+.3f}・EURUSD {r.diff_eur:+.3f}（{'同じ向き' if r.same else '逆'}）  まとめて {r.low:+.3f} → {r.high:+.3f}  "
            f"差 {E.fmt(r['diff'], r.lo, r.hi)}  p {r.p:.3f}・q {r.q:.2f}")
    say("### 上の候補を組み合わせた切り口（事後。仮説の材料）")
    A["dep_hi"] = A.groupby("sym").dep_last.transform(lambda v: v > v.median())
    A["fast"] = A.groupby("sym").rise_1h.transform(lambda v: v > v.median())
    A["clean"] = A.pokes == 0
    for nm, q in (("最後の反応から深く離れて戻ってきた線（dep_last が中央値より上）", A.dep_hi), ("浅い（中央値以下）", ~A.dep_hi),
                  ("はみ出しのない線（pokes = 0）", A.clean), ("はみ出しのある線", ~A.clean),
                  ("直前1時間で速く近づいた（rise_1h が中央値より上）", A.fast), ("ゆっくり近づいた", ~A.fast),
                  ("深く離れた × はみ出しなし", A.dep_hi & A.clean), ("深く離れた × 速く近づいた", A.dep_hi & A.fast),
                  ("深く離れた × はみ出しなし × 速く近づいた", A.dep_hi & A.clean & A.fast),
                  ("浅い × ゆっくり", ~A.dep_hi & ~A.fast)):
        x = A[q]
        lo, hi = E.ci(x["e5_br0"], x["date"], rng)
        ln, hn = E.ci(x["e5_br1"], x["date"], rng)
        say(f"- {nm}: {int(x.e5_br0.notna().sum())}件  枠 {E.fmt(x.e5_br0.mean(), lo, hi)}  コスト込み {E.fmt(x.e5_br1.mean(), ln, hn)}  "
            f"XAUUSD {x[x.sym == 'XAUUSD'].e5_br0.mean():+.3f}／{x[x.sym == 'XAUUSD'].e5_br1.mean():+.3f}・"
            f"EURUSD {x[x.sym == 'EURUSD'].e5_br0.mean():+.3f}／{x[x.sym == 'EURUSD'].e5_br1.mean():+.3f}")
    say("### 時刻（UTC、4時間ごと。枠／件数）")
    A["hour"] = pd.to_datetime(A["t"], unit="s", utc=True).dt.hour
    for s in T:
        x = A[A.sym == s]
        say(f"- {s}: " + "  ".join(f"{h}〜{h + 3}時 {g.e5_br0.mean():+.3f}（{int(g.e5_br0.notna().sum())}）" for h, g in x.groupby(x.hour // 4 * 4)))

    say()
    say("## 4. スプレッドがいくらなら残るか（AOI、「5分足の終値が線の上」。枠の平均を価格に直したもの＝これより狭いスプレッドなら平均が正）")
    for s, tag, sp, unit, u in SYMS:
        a = T[s][T[s].grp == "AOI"].dropna(subset=["e5_br0"])
        g = (a.e5_br0 * a.atr).mean() * unit
        g60 = (a.e5_ret_60.clip(-5, 5) * a.atr).mean() * unit
        say(f"- {s}: ±1ATR の枠 {g:+.2f}{u}・60分で出る {g60:+.2f}{u}（仮定したスプレッド {sp * unit:g}{u}、ATR の中央値 {a.atr.median() * unit:.1f}{u}）。"
            f"年ごと（枠、{u}）: " + "  ".join(f"{y} {(x.e5_br0 * x.atr).mean() * unit:+.2f}" for y, x in a.groupby("year")))

    (OUT / "focus.out").write_text("\n".join(lines) + "\n")
    plot()


def plot():
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    mins = [5, 10, 15, 30, 60, 120, 240]
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=150, sharey=True, facecolor=SURFACE)
    for ax, (sym, tag, *_r) in zip(axes, SYMS):
        Pth = pd.read_csv(ROOT / f"studies/06-aoi-v8-detection/results/exec_5m{tag}/path.csv")
        Pth = Pth[(Pth.set == "touch") & Pth.minute.isin(mins)]
        ax.set_facecolor(SURFACE)
        xs = np.arange(len(mins))
        for g, label, color in GROUPS:
            x = Pth[Pth.grp == g].set_index("minute").loc[mins]
            ax.fill_between(xs, x.lo, x.hi, color=color, alpha=0.12, lw=0, zorder=2)
            ax.plot(xs, x["mean"], color=color, lw=2, marker="o", ms=5, mec=SURFACE, mew=1.2, label=label, zorder=3)
            ax.text(xs[-1] + 0.12, x["mean"].iloc[-1], f"{x['mean'].iloc[-1]:+.2f}", va="center", fontsize=8.5, color=INK)
        ax.axhline(0, color=MUTED, lw=0.8, zorder=1)
        ax.set_xticks(xs, [f"{m}分" for m in mins])
        ax.set_xlim(-0.3, len(mins) - 0.3)
        ax.set_title(f"{sym}（5分足、探索期間）", fontsize=10, color=INK, loc="left")
        ax.grid(axis="y", color=GRID, zorder=0)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.set_xlabel("線に届いてからの時間", fontsize=8.5, color=MUTED)
    axes[0].set_ylabel("線からの位置の平均（ATR、スプレッドなし）", fontsize=9, color=MUTED)
    axes[0].legend(frameon=False, fontsize=8.5, loc="upper left", labelcolor=INK)
    fig.suptitle("AOI の線は、届いてから1時間ほどかけて進む。ただの高値は、最初の5分で跳ねたあと進まない", fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.005, "線に届いた5分足で線の価格に約定したとして、その後の5分足の終値の位置。帯は95%区間（日ごとにまとめたブートストラップ）", fontsize=7.5, color=MUTED)
    fig.subplots_adjust(left=0.07, right=0.97, top=0.86, bottom=0.17, wspace=0.05)
    fig.savefig(OUT / "path_after_touch.png", facecolor=SURFACE)


if __name__ == "__main__":
    main()
