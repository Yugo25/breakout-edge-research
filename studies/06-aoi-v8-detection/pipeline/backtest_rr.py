"""AOI 検出 第8.2版の候補（tip_aoi.PARAMS_V82）の事象で、TP を 1R・1.5R に固定して入ったときの成績（探索的な記述）。

売買の規則は docs/algorithms/outcome-rules.md の Entry A（ブレイク足の終値で入る。SL はブレイク足の外 スプレッド + 0.05ATR）と
§2.1 の hit_kr。観測は24本（RP-004 と同じ）、期限切れは24本目の終値で決済。成果は探索期間だけで計算する
（確認期間・保留期間は事前登録まで開けない）。比較の基準として、
  - ランダムな値動きの目安 (R − スプレッド) / ((k + 1)·R)
  - 条件をそろえたランダムな足（同じ年・UTC の時・向き、R ÷ ATR が ±20%。src/breakout/baseline.py と同じ選び方）
  - 第7版（固定済み）の事象に同じ規則を当てたもの
を並べる。

使い方: python3 studies/06-aoi-v8-detection/pipeline/backtest_rr.py
出力:   studies/06-aoi-v8-detection/results/backtest_rr/summary.out、summary.csv、by_year.csv、equity.png
"""
import datetime as dt
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tip_aoi  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.aoi import PARAMS_V7, detect_events  # noqa: E402
from breakout.baseline import build_pool  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.outcomes import _entry_sl_future, hit_kr  # noqa: E402
from breakout.splits import split_of  # noqa: E402

WORK = ROOT / "work/aoi_v8"
OUT = ROOT / "studies/06-aoi-v8-detection/results/backtest_rr"
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

HORIZON = 24
MULTS = (1.0, 1.5)
SPREADS = (0.25, 0.35, 0.50)
MAIN_SPREAD = 0.35
SL_EXTRA_ATR = 0.05
OUTCOME_SPLITS = {"explore"}
SEED = 20261109
B = 2000
K_RAND = 5
RISK_TOL = 0.20

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def boot_mean(x, groups, rng, b=B):
    """日（UTC）ごとにまとめて復元抽出したときの平均の 95% 区間。"""
    x = np.asarray(x, float)
    idx_by = pd.Series(range(len(x))).groupby(np.asarray(groups)).apply(list).tolist()
    m = []
    for _ in range(b):
        pick = rng.integers(0, len(idx_by), len(idx_by))
        sel = np.concatenate([idx_by[j] for j in pick])
        m.append(x[sel].mean())
    return np.percentile(m, [2.5, 97.5])


def exit_bar(bars, b, d, A, spread, mult):
    """決済した足の番号（SL・TP・期限）。同時に1ポジションだけ持つ場合の重なりの判定に使う。"""
    entry, sl, fut = _entry_sl_future(bars, b, d, A, spread, SL_EXTRA_ATR, HORIZON)
    tp = entry + mult * (entry - sl)
    for k, x in enumerate(fut, 1):
        if x["l"] <= sl or x["h"] >= tp:
            return b + k
    return b + len(fut)


def max_dd(r):
    eq = np.cumsum(r)
    peak = np.maximum.accumulate(np.concatenate([[0.0], eq]))[1:]
    return float((peak - eq).max()) if len(r) else 0.0


def longest_loss(r):
    best = cur = 0
    for v in r:
        cur = cur + 1 if v < 0 else 0
        best = max(best, cur)
    return best


def outcomes(bars, ev, spread):
    rows = []
    for e in ev:
        d = 1 if e["dir"] == "long" else -1
        row = dict(b=e["b"], dir=e["dir"], t=bars[e["b"]]["t"], atr=e["atr"])
        for k in MULTS:
            o = hit_kr(bars, e["b"], d, e["atr"], spread, k, SL_EXTRA_ATR, HORIZON)
            if o is None:
                row = None
                break
            row[f"hit_{k:g}"] = o["hit"]
            row[f"net_{k:g}"] = o["net"]
            row[f"res_{k:g}"] = o["resolved"]
            row["risk_atr"] = o["risk_atr"]
            R = o["risk_atr"] * e["atr"]
            row[f"rw_{k:g}"] = (R - spread) / ((k + 1) * R)
            row[f"exit_{k:g}"] = exit_bar(bars, e["b"], d, e["atr"], spread, k)
        if row:
            rows.append(row)
    t = pd.DataFrame(rows)
    t["date"] = pd.to_datetime(t["t"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    t["year"] = pd.to_datetime(t["t"], unit="s", utc=True).dt.year
    return t


def solo(t, k):
    """同時に1ポジションだけ：前の取引の決済より前（同じ足を含む）のブレイクは見送る。"""
    keep, free = [], -1
    for i, (b, x) in enumerate(zip(t["b"], t[f"exit_{k:g}"])):
        if b >= free:
            keep.append(i)
            free = x
    return t.iloc[keep]


def matched_random(bars, atr, t, pool, spread, seed):
    rnd = random.Random(seed)
    rows = []
    for b, dr, r0 in zip(t["b"], t["dir"], t["risk_atr"]):
        d = 1 if dr == "long" else -1
        tt = dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc)
        cand = [i for i, r in pool[(tt.year, tt.hour, d)] if i != b and abs(r - r0) <= RISK_TOL * r0]
        for i in rnd.sample(cand, min(K_RAND, len(cand))):
            row = dict(event_b=b)
            for k in MULTS:
                o = hit_kr(bars, i, d, atr[i - 1], spread, k, SL_EXTRA_ATR, HORIZON)
                row[f"hit_{k:g}"], row[f"net_{k:g}"] = o["hit"], o["net"]
            rows.append(row)
    return pd.DataFrame(rows)


def describe(t, k, rng, label):
    h, n_, rw = f"hit_{k:g}", f"net_{k:g}", f"rw_{k:g}"
    n = len(t)
    w = int(t[h].sum())
    lo, hi = wilson(w, n)
    blo, bhi = boot_mean(t[n_], t["date"], rng)
    r = t[n_].to_numpy()
    gain, loss = r[r > 0].sum(), -r[r < 0].sum()
    return dict(label=label, k=k, n=n, win=w / n, win_lo=lo, win_hi=hi, rw=t[rw].mean(),
                breakeven=1 / (1 + k), net=r.mean(), net_lo=blo, net_hi=bhi, total=r.sum(),
                pf=gain / loss if loss else float("inf"), unresolved=1 - t[f"res_{k:g}"].mean(),
                max_dd=max_dd(r), max_losing=longest_loss(r), risk_atr_med=t["risk_atr"].median())


def fmt(d):
    return (f"{d['n']:,}件  勝率 {d['win']:.1%}（{d['win_lo']:.1%}〜{d['win_hi']:.1%}）  "
            f"ランダムの目安 {d['rw']:.1%}  Net R 平均 {d['net']:+.3f}（{d['net_lo']:+.3f}〜{d['net_hi']:+.3f}）  "
            f"合計 {d['total']:+.1f}R  PF {d['pf']:.2f}  最大DD {d['max_dd']:.1f}R  最長連敗 {d['max_losing']}  "
            f"期限切れ {d['unresolved']:.1%}")


def main():
    rng = np.random.default_rng(SEED)
    bars = load_bars()
    atr = atr_series(bars, 14)

    cache = WORK / "v82_events_xauusd.json"
    if cache.exists():
        ev82 = json.loads(cache.read_text())
    else:
        ev82, _ = tip_aoi.detect(bars, tip_aoi.PARAMS_V82)
        cache.write_text(json.dumps(ev82))
    ev7, _, _ = detect_events(bars, PARAMS_V7)

    def explore(ev):
        return [e for e in ev if split_of(bars, e["b"], HORIZON) in OUTCOME_SPLITS]

    x82, x7 = explore(ev82), explore(ev7)
    say("# AOI 第8.2版の候補：TP 1R・1.5R の成績（探索期間のみ）")
    say(f"データ: XAUUSD 1h（Dukascopy bid）。事象（全期間）: 第8.2版 {len(ev82):,}件、第7版 {len(ev7):,}件。"
        f"うち探索期間（観測{HORIZON}本が区分をまたぐものを除く）: 第8.2版 {len(x82):,}件、第7版 {len(x7):,}件")
    say(f"規則: ブレイク足の終値で入る。SL はブレイク足の外（スプレッド + {SL_EXTRA_ATR}ATR）。TP = k×R。"
        f"同じ足で TP と SL の両方に触れたら負け。{HORIZON}本で決着しなければ終値で決済")

    rows, yrows = [], []
    for spread in SPREADS:
        t82 = outcomes(bars, x82, spread)
        t7 = outcomes(bars, x7, spread)
        main_ = spread == MAIN_SPREAD
        if main_:
            pool = build_pool(bars, atr, "explore", HORIZON, spread, SL_EXTRA_ATR)
            rnd = matched_random(bars, atr, t82, pool, spread, SEED)
            t82.to_csv(WORK / "v82_rr_table.csv", index=False)
        say()
        say(f"## スプレッド {spread:.2f}ドル" + ("（主）" if main_ else "（感度分析）"))
        for k in MULTS:
            say(f"### RR 1:{k:g}（損益分岐の勝率 {1 / (1 + k):.1%}、スプレッド込みの分岐はランダムの目安と同じ）")
            sets = [("第8.2版 全体", t82), ("第8.2版 買い", t82[t82["dir"] == "long"]),
                    ("第8.2版 売り", t82[t82["dir"] == "short"]), ("第8.2版 同時に1ポジション", solo(t82, k)),
                    ("第7版 全体（参考）", t7)]
            for label, tt in sets:
                d = describe(tt, k, rng, label)
                d["spread"] = spread
                rows.append(d)
                say(f"- {label}: " + fmt(d))
            if main_:
                hr, nr = rnd[f"hit_{k:g}"].mean(), rnd[f"net_{k:g}"].mean()
                say(f"- 条件をそろえたランダムな足（{len(rnd):,}本）: 勝率 {hr:.1%}  Net R 平均 {nr:+.3f}")
                rows.append(dict(label="ランダムな足", k=k, n=len(rnd), win=hr, net=nr, spread=spread))
                d = t82.assign(y=t82[f"net_{k:g}"]).merge(
                    rnd.groupby("event_b")[f"net_{k:g}"].mean().rename("r").reset_index(),
                    left_on="b", right_on="event_b")
                diff = d["y"] - d["r"]
                lo, hi = boot_mean(diff, d["date"], rng)
                say(f"- 事象 − ランダムな足（対応のある差）: Net R {diff.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
                for dr, lab in (("long", "買い"), ("short", "売り")):
                    m = d["dir"] == dr
                    lo, hi = boot_mean(diff[m], d.loc[m, "date"], rng)
                    say(f"  - {lab}: ランダムな足の Net R {d.loc[m, 'r'].mean():+.3f}、差 {diff[m].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
                for y, g in t82.groupby("year"):
                    yrows.append(dict(k=k, year=y, n=len(g), win=g[f"hit_{k:g}"].mean(), rw=g[f"rw_{k:g}"].mean(),
                                      net=g[f"net_{k:g}"].mean(), total=g[f"net_{k:g}"].sum()))
                if main_:
                    eq = t82.sort_values("t")[f"net_{k:g}"].cumsum().to_numpy()
                    np.save(WORK / f"eq_{k:g}.npy", eq)

    pd.DataFrame(rows).to_csv(OUT / "summary.csv", index=False, float_format="%.6g")
    yr = pd.DataFrame(yrows)
    yr.to_csv(OUT / "by_year.csv", index=False, float_format="%.6g")
    say()
    say(f"## 年ごと（スプレッド {MAIN_SPREAD}）")
    for k in MULTS:
        g = yr[yr["k"] == k]
        say(f"RR 1:{k:g}: " + "  ".join(f"{int(r.year)} {r.net:+.2f}R/件（{int(r.n)}件）" for r in g.itertuples())
            + f"  → プラスの年 {int((g['net'] > 0).sum())}/{len(g)}")
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")
    plot(t82_dates=pd.read_csv(WORK / "v82_rr_table.csv"))


def plot(t82_dates):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    t = t82_dates.sort_values("t")
    x = pd.to_datetime(t["t"], unit="s", utc=True)
    fig, ax = plt.subplots(figsize=(9, 4), dpi=150)
    for k, c in zip(MULTS, ("#5B7FB0", "#C0504D")):
        ax.plot(x, t[f"net_{k:g}"].cumsum(), color=c, lw=1.2, label=f"RR 1:{k:g}")
    ax.axhline(0, color="#999", lw=0.8)
    ax.set_ylabel("累積 R（スプレッド 0.35ドル込み）")
    ax.set_title(f"AOI 第8.2版の候補：全事象に入った場合の累積損益（XAUUSD 1h、探索期間 {len(t):,}件）", fontsize=10)
    ax.legend(frameon=False)
    ax.grid(color="#eee")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "equity.png")


if __name__ == "__main__":
    main()
