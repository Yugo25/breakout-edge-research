"""RP-006：1h の確定ブレイクのあと、5分足のきっかけが早く出た取引ほど成績が良いか（studies/08-rp006-entry-timing/plan.md）。

事象：AOI検出 第8.4版の候補の確定ブレイク（XAUUSD・EURUSD、Dukascopy）。執行：第8.6版の候補（v86.exec_trade、P86 の既定）。
早い＝確定から30分以内にきっかけが出た取引、遅い＝35〜120分。

使い方:
  python3 studies/08-rp006-entry-timing/pipeline/analyze.py                       # 探索期間の記述（E1〜E6）
  python3 studies/08-rp006-entry-timing/pipeline/analyze.py --split forward        # 前向き期間：件数だけ（成績は計算しない）
  python3 studies/08-rp006-entry-timing/pipeline/analyze.py --split forward --final  # 事前登録した検定 F1〜F3（1回だけ。計画 §4.3 の条件を満たしてから）
出力: studies/08-rp006-entry-timing/results/<split>/summary.out・trades.csv.gz、探索では studies/08-rp006-entry-timing/results/trials.csv
"""
import argparse
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
sys.path.insert(0, str(ROOT / "src"))
import tip_aoi as T  # noqa: E402
import v84  # noqa: E402
import v86  # noqa: E402
from v86_test import M5  # noqa: E402
from breakout.data import load_bars  # noqa: E402
from breakout.splits import PERIODS, split_of  # noqa: E402

SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008}   # 決定 No.17
SEED = 20261113
B = 4000
EARLY = 30            # 分。早い＝wait ≤ 30、遅い＝wait > 30（35〜120）
P84 = v84.PARAMS_V84
P = dict(v86.P86)
PNOW = dict(v86.P86, trigger="now")
XS = (0.5, 0.25, 1.0)  # 方向の確率の幅（×ATR）。0.5 が主
BINS = [(5, 5, "5分"), (10, 15, "10〜15分"), (20, 30, "20〜30分"), (35, 60, "35〜60分"), (65, 120, "65〜120分")]
lines = []


def say(s=""):
    lines.append(s)
    print(s)


# ---------- 事象 ----------

def build(sym, split):
    """split の区分の事象（AOI＝第8.4版、属性は第8.6版）と、比較の相手（ただの高値）。v86_test.build と同じ定義で区分を選べるようにしたもの。"""
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    ev, atr = v84.detect(bars, P84)
    mir = T.mirror(bars)
    lg = {1: v84.Long84(bars, atr, P84), -1: v84.Long84(mir, atr, P84)}
    rows, evset = [], set()
    for e in ev:
        evset.add(e["b"])
        if split_of(bars, e["b"], 27) != split:
            continue
        d = 1 if e["dir"] == "long" else -1
        bs = bars if d == 1 else mir
        a = v86.annotate(lg[d], bs, e["b"], d * e["L"], e["atr"], P84)
        rows.append(dict(grp="AOI", sym=sym, b=e["b"], d=d, t=bars[e["b"]]["t"], atr=e["atr"],
                         cand86=not a["sweep"] and not a["blank_mid"]))
    for b in range(200, len(bars) - 30):
        A = atr[b - 1]
        if b in evset or not A or split_of(bars, b, 27) != split:
            continue
        for d, bs in ((1, bars), (-1, mir)):
            M = max(T.body_hi(bs[q]) for q in range(b - 12, b))
            if bs[b]["c"] > M + P84["brk"] * A:
                rows.append(dict(grp="ただの高値", sym=sym, b=b, d=d, t=bars[b]["t"], atr=A, cand86=False))
    return bars, pd.DataFrame(rows)


def first_hit(H, L, q0, q1, p0, x):
    """q0〜q1-1 の5分足で、p0 + x と p0 − x のどちらに先に届くか。1＝上、0＝下。同じ足で両方・届かない→NaN。"""
    for q in range(q0, q1):
        up, dn = H[q] >= p0 + x, L[q] <= p0 - x
        if up and dn:
            return np.nan
        if up:
            return 1.0
        if dn:
            return 0.0
    return np.nan


def simulate(sym, bars, E, m5, with_dir):
    pivs = {1: v86.swing_highs(m5.h, P["tp_piv"]), -1: v86.swing_highs(-m5.l, P["tp_piv"])}
    pivo = {1: v86.swing_highs(-m5.l, P["sl_piv"]), -1: v86.swing_highs(m5.h, P["sl_piv"])}
    out = []
    for e in E.itertuples():
        x = bars[e.b]
        X = m5.al(e.d)
        Hb, Lb, Cb = (x["h"], x["l"], x["c"]) if e.d == 1 else (-x["l"], -x["h"], -x["c"])
        args = (m5.t, X, pivs[e.d], pivo[e.d], e.d, x["t"], Hb, Lb, e.atr)
        r1 = v86.exec_trade(*args, SPREADS[sym], P)
        if r1 is None:
            continue
        r0 = v86.exec_trade(*args, 0.0, P)
        rn = v86.exec_trade(*args, SPREADS[sym], PNOW)
        row = dict(i=e.Index, skip=r1["skip"], net=r1.get("net", np.nan), net0=r0.get("net", np.nan) if r0 else np.nan,
                   wait=r1.get("wait", np.nan), res=r1.get("res", ""), rr=r1.get("rr", np.nan), r_atr=r1.get("r_atr", np.nan),
                   spread_r=r1.get("spread_r", np.nan), net_ref=rn.get("net", np.nan) if rn and rn["skip"] == "" else np.nan)
        if with_dir:
            H, L_ = X[0], X[1]
            j0 = int(np.searchsorted(m5.t, x["t"] + 3600))
            iend = int(np.searchsorted(m5.t, x["t"] + 3600 * (P["horizon_h"] + 1)))
            for xa in XS:
                row[f"dref{xa}"] = first_hit(H, L_, j0, iend, Cb, xa * e.atr)
                row[f"dir{xa}"] = (first_hit(H, L_, r1["j"] + 1, iend, X[3][r1["j"]], xa * e.atr)
                                   if r1["skip"] == "" else np.nan)
        out.append(row)
    return pd.DataFrame(out).set_index("i")


# ---------- 区間 ----------

def _day_sums(df, col, mask):
    codes, _ = pd.factorize(df.date)
    n = codes.max() + 1
    x = df[col].to_numpy(float)
    ok = mask.to_numpy() & ~np.isnan(x)
    return np.bincount(codes, np.where(ok, x, 0.0), n), np.bincount(codes, ok * 1.0, n)


def ci_mean(df, col, mask, rng):
    s, c = _day_sums(df, col, mask)
    if c.sum() < 5:
        return np.nan, np.nan, np.nan, int(c.sum())
    p = rng.integers(0, len(s), (B, len(s)))
    lo, hi = np.percentile(s[p].sum(1) / np.maximum(1, c[p].sum(1)), [2.5, 97.5])
    return s.sum() / c.sum(), lo, hi, int(c.sum())


def ci_diff(df, col, m1, m2, rng):
    s1, c1 = _day_sums(df, col, m1)
    s2, c2 = _day_sums(df, col, m2)
    if c1.sum() < 5 or c2.sum() < 5:
        return np.nan, np.nan, np.nan, int(c1.sum()), int(c2.sum())
    p = rng.integers(0, len(s1), (B, len(s1)))
    d = s1[p].sum(1) / np.maximum(1, c1[p].sum(1)) - s2[p].sum(1) / np.maximum(1, c2[p].sum(1))
    lo, hi = np.percentile(d, [2.5, 97.5])
    return s1.sum() / c1.sum() - s2.sum() / c2.sum(), lo, hi, int(c1.sum()), int(c2.sum())


TRIALS = []


def diff_line(name, df, col, m1, m2, rng, pct=False):
    est, lo, hi, n1, n2 = ci_diff(df, col, m1, m2, rng)
    a = df.loc[m1, col].mean()
    b = df.loc[m2, col].mean()
    TRIALS.append(dict(analysis=name, metric=col, n_early=n1, n_late=n2, early=a, late=b, diff=est, lo=lo, hi=hi))
    if pct:
        return f"- {name}：早い {a:.1%}（{n1:,}）／遅い {b:.1%}（{n2:,}）  差 {est * 100:+.1f}pt（{lo * 100:+.1f}〜{hi * 100:+.1f}）"
    return f"- {name}：早い {a:+.3f}（{n1:,}）／遅い {b:+.3f}（{n2:,}）  差 {est:+.3f}（{lo:+.3f}〜{hi:+.3f}）"


# ---------- 本体 ----------

def load(split, with_plain):
    parts = []
    for sym in SPREADS:
        bars, E = build(sym, split)
        if E.empty:                      # 前向き期間のデータがまだない
            continue
        if not with_plain:
            E = E[E.grp == "AOI"]
        m5 = M5(sym)
        R = pd.concat([simulate(sym, bars, E[E.grp == "AOI"], m5, True),
                       simulate(sym, bars, E[E.grp != "AOI"], m5, False)])
        X = E.join(R, how="inner")
        X["date"] = pd.to_datetime(X.t, unit="s", utc=True).dt.strftime("%Y-%m-%d")
        X["year"] = X.date.str[:4].astype(int)
        parts.append(X)
    if not parts:
        return pd.DataFrame(columns=["grp", "skip", "wait", "net", "cand86", "dir0.5"])
    return pd.concat(parts, ignore_index=True)


def wait_bin(w):
    for a, b, name in BINS:
        if a <= w <= b:
            return name
    return ""


def explore(X, rng, out):
    A = X[X.grp == "AOI"].copy()
    tr = A[A.skip == ""].copy()
    tr["bin"] = tr.wait.map(wait_bin)
    early, late = tr.wait <= EARLY, tr.wait > EARLY
    say("# RP-006 探索：1h の確定ブレイクのあと、早く入るほど成績が良いか（探索期間、XAUUSD・EURUSD、Dukascopy）")
    say("執行：第8.6版の候補（P86 の既定）。早い＝確定から30分以内のきっかけ、遅い＝35〜120分。区間は日単位のブートストラップ 95%（4,000回）。")
    say(f"事象 {len(A):,}（第8.6版の候補 {int(A.cand86.sum()):,}）・取引 {len(tr):,}・見送り：" +
        "・".join(f"{k} {n}" for k, n in A[A.skip != ''].skip.value_counts().items()))

    say("\n## E1. 待ち時間ごとの成績（AOI の事象すべて）")
    say("| 待ち | 取引 | 勝率 | Net R コストなし | Net R コスト込み（区間） | R÷ATR 中央値 | スプレッド÷R 中央値 |")
    say("|---|---|---|---|---|---|---|")
    for _, _, name in BINS:
        m = tr.bin == name
        g = tr[m]
        est, lo, hi, n = ci_mean(tr, "net", m, rng)
        say(f"| {name} | {len(g):,} | {(g.res == 'TP').mean():.1%} | {g.net0.mean():+.3f} | {est:+.3f}（{lo:+.3f}〜{hi:+.3f}） | "
            f"{g.r_atr.median():.2f} | {g.spread_r.median():.1%} |")
    say(diff_line("Net R コスト込み・≤30分 − 35〜120分", tr, "net", early, late, rng))
    say(diff_line("Net R コストなし・≤30分 − 35〜120分", tr, "net0", early, late, rng))
    say(diff_line("Net R コスト込み・≤15分 − 20〜120分", tr, "net", tr.wait <= 15, tr.wait > 15, rng))
    say(diff_line("Net R コスト込み・5分 − 10〜120分", tr, "net", tr.wait <= 5, tr.wait > 5, rng))
    c = tr[["wait", "net"]].corr(method="spearman").iloc[0, 1]
    say(f"- 待ち時間と Net R（コスト込み）の順位相関：{c:+.3f}（{len(tr):,}取引）")
    K = tr[tr.cand86]
    say(diff_line("第8.6版の候補・Net R コスト込み・≤30分 − 35〜120分", K, "net", K.wait <= EARLY, K.wait > EARLY, rng))

    say("\n## E2. 入った後の方向の確率（入値から ±x×ATR のどちらに先に届くか。偏りなしで 50%）")
    for xa in XS:
        col = f"dir{xa}"
        est, lo, hi, n = ci_mean(tr, col, tr[col].notna(), rng)
        say(f"- ±{xa}ATR・すべての取引：{est:.1%}（{lo:.1%}〜{hi:.1%}、{n:,}）")
        say("  " + diff_line(f"±{xa}ATR・≤30分 − 35〜120分", tr, col, early, late, rng, pct=True))
    say("| 待ち | ±0.5ATR でブレイク方向が先 | 件数 |")
    say("|---|---|---|")
    for _, _, name in BINS:
        m = (tr.bin == name) & tr["dir0.5"].notna()
        est, lo, hi, n = ci_mean(tr, "dir0.5", m, rng)
        say(f"| {name} | {est:.1%}（{lo:.1%}〜{hi:.1%}） | {n:,} |")

    say("\n## E3. 選ばれ方と入値を分ける：同じ事象を 1h の終値で入った場合")
    say("1h の終値で成行・SL＝1h ブレイク足の端・TP は同じ規則（`trigger=\"now\"`、コスト込み）と、1h の終値から ±0.5ATR の方向。")
    A["grp2"] = np.where(A.skip == "", A.wait.map(wait_bin), A.skip)
    say("| きっかけ | 事象 | 1h 終値で入った Net R（区間） | 1h 終値から ±0.5ATR でブレイク方向が先 | 実際の執行の Net R |")
    say("|---|---|---|---|---|")
    for name in [b[2] for b in BINS] + ["タイムアウト", "否定"]:
        m = A.grp2 == name
        e1, l1, h1, _ = ci_mean(A, "net_ref", m, rng)
        e2, l2, h2, _ = ci_mean(A, "dref0.5", m & A["dref0.5"].notna(), rng)
        real = A.loc[m, "net"].mean()
        say(f"| {name} | {int(m.sum()):,} | {e1:+.3f}（{l1:+.3f}〜{h1:+.3f}） | {e2:.1%}（{l2:.1%}〜{h2:.1%}） | "
            + ("—" if np.isnan(real) else f"{real:+.3f}") + " |")
    ea, la = (A.skip == "") & (A.wait <= EARLY), (A.skip == "") & (A.wait > EARLY)
    say(diff_line("1h 終値で入った Net R・きっかけ ≤30分の事象 − 35〜120分の事象", A, "net_ref", ea, la, rng))
    say(diff_line("1h 終値から ±0.5ATR・きっかけ ≤30分の事象 − 35〜120分の事象", A, "dref0.5", ea, la, rng, pct=True))

    say("\n## E4. 本人の規則（30分以内だけ）と現行（2時間まで）")
    yrs = sum(max(0, min(b, A.t.max()) - max(a, A.t.min())) for n_, a, b in PERIODS if n_ == "explore") / (365.25 * 86400)
    for name, m in (("30分以内だけ", early), ("2時間まで（現行）", tr.wait <= 120)):
        g = tr[m]
        est, lo, hi, n = ci_mean(tr, "net", m, rng)
        say(f"- {name}：{n:,}取引（1年あたり {n / yrs:.0f}）  平均 {est:+.3f}R（{lo:+.3f}〜{hi:+.3f}）  1年あたりの合計 {g.net.sum() / yrs:+.1f}R（コスト込み）")
    say(f"  （探索期間の長さ {yrs:.2f}年）")

    say("\n## E5. ただの高値のブレイクに同じ執行（AOI に特有か）")
    P_ = X[(X.grp != "AOI") & (X.skip == "")]
    say(f"- 取引 {len(P_):,}")
    say(diff_line("ただの高値・Net R コスト込み・≤30分 − 35〜120分", P_, "net", P_.wait <= EARLY, P_.wait > EARLY, rng))
    say(diff_line("ただの高値・Net R コストなし・≤30分 − 35〜120分", P_, "net0", P_.wait <= EARLY, P_.wait > EARLY, rng))

    say("\n## E6. 銘柄・年")
    for sym in SPREADS:
        g = tr[tr.sym == sym]
        say(diff_line(f"{sym}・Net R コスト込み・≤30分 − 35〜120分", g, "net", g.wait <= EARLY, g.wait > EARLY, rng))
        say(diff_line(f"{sym}・±0.5ATR・≤30分 − 35〜120分", g, "dir0.5", g.wait <= EARLY, g.wait > EARLY, rng, pct=True))
    yy = tr.groupby(["sym", "year"]).apply(lambda g: g.loc[g.wait <= EARLY, "net"].mean() - g.loc[g.wait > EARLY, "net"].mean())
    pos = int((yy > 0).sum())
    say(f"- 年ごとの差（≤30分 − 35〜120分、コスト込み）がプラスの区分：{pos}/{len(yy)}  " +
        "  ".join(f"{s[:3]}{y} {v:+.2f}" for (s, y), v in yy.items()))
    sd = tr.net.std()
    say(f"\n## 参考：Net R（コスト込み）の標準偏差 {sd:.2f}R、早い群の割合 {early.mean():.0%}")

    tr.drop(columns=["bin"]).to_csv(out / "trades.csv.gz", index=False, float_format="%.6g")
    with open(ROOT / "studies/08-rp006-entry-timing/results/trials.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "split", "analysis", "metric", "n_early", "n_late", "early", "late", "diff", "lo", "hi"])
        w.writeheader()
        for r in TRIALS:
            w.writerow({"date": dt.date.today().isoformat(), "split": "explore",
                        **{k: (f"{v:.4f}" if isinstance(v, float) else v) for k, v in r.items()}})


def forward(X, rng, out, final):
    A = X[X.grp == "AOI"]
    tr = A[A.skip == ""]
    early, late = tr.wait <= EARLY, tr.wait > EARLY
    say("# RP-006 前向きテスト（2026-11-16 以降、XAUUSD・EURUSD、Dukascopy）")
    say(f"事象 {len(A):,}・取引 {len(tr):,}（早い {int(early.sum()):,}・遅い {int(late.sum()):,}）。計画 §4.3：遅い群が100件に達した最初の月末に1回だけ検定する")
    if not final:
        say("成績は計算していない（--final で検定）。")
        return
    say(diff_line("F1（主）Net R コスト込み・≤30分 − 35〜120分", tr, "net", early, late, rng))
    est, lo, hi, n = ci_mean(tr, "net", early, rng)
    say(f"- F2 ≤30分の Net R コスト込み：{est:+.3f}（{lo:+.3f}〜{hi:+.3f}、{n:,}取引）")
    say(diff_line("F3 ±0.5ATR でブレイク方向が先・≤30分 − 35〜120分", tr, "dir0.5", early, late, rng, pct=True))
    K = tr[tr.cand86]
    say(diff_line("参考（判定に使わない）第8.6版の候補・F1", K, "net", K.wait <= EARLY, K.wait > EARLY, rng))
    tr.to_csv(out / "trades.csv.gz", index=False, float_format="%.6g")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="explore", choices=["explore", "forward"])
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    out = ROOT / f"studies/08-rp006-entry-timing/results/{a.split}"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    X = load(a.split, with_plain=a.split == "explore")
    if a.split == "explore":
        explore(X, rng, out)
    else:
        forward(X, rng, out, a.final)
    (out / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
