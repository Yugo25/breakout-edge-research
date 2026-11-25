"""1h足の AOI 確定ブレイクのあと、ブレイク方向に動きやすいか（継続性）を測る（探索的な記述、探索期間のみ）。

本人の問い（2026-11-11）：1h の規模で勝つ（SL を反対側、1:1 で利確）ことではなく、「有効な AOI と有効なブレイクを確認したら、
その方向に価格が動きやすい」という偏りがあるか。あれば、5分足の執行モデルでその方向に小さく取る論理が通る。

事象：第8.4版の候補の確定ブレイク（XAUUSD・EURUSD、探索期間）。向きをそろえ（売りは上下を反転）、ATR（1h、ブレイク足の1本前まで）で割る。
比較の相手：
  ランダム ：同じ銘柄・同じ年・同じ時刻（UTC）の探索期間の 1h 足を、事象1件につき RAND 本。向きは事象と同じにする
             （金は10年で大きく上げたので、買いの事象は相場全体の上げだけでもプラスに出る。それを差し引くため）
  ただの高値：直近12本の実体の高値を 0.32×ATR 超えて終値で抜けた足で、事象でないもの（exec_5m.py と同じ）。事象の5倍まで
物差し（すべて5分足の bid、スプレッドなしの「動きやすさ」。4. だけコストも入れる）：
  1. 方向つきの値動き：ブレイク足の終値から n 本（5分足）あとの終値まで ÷ ATR。n＝1〜288（5分〜24時間）
  2. 小さい対称の枠：終値から ±x×ATR のどちらに先に届くか（x＝0.1・0.25・0.5・1.0、24時間まで）。
     同じ5分足で両方に届いたら「決まらない」として除き、その割合も出す
  3. 遅れて始めた値動き：終値から s 本あと（0・1時間・2時間・4時間）から、さらに 1時間・4時間の値動き
  4. 5分足のシグナル：5分足のスイングハイ（k=3）を終値で下から上へ抜けた足（売りは逆）を、確定から6時間以内ですべて拾い、
     SL＝スイングのあとの起点、TP＝1.5R、4時間で決済。ブレイク方向のシグナル・逆方向のシグナル・ランダムな時間の同じ向きのシグナルを比べる
     （「1h のブレイクが、5分足のシグナルの成績を良くするか」をそのまま測る）
区間は日単位のブートストラップ 95%。

使い方: python3 studies/06-aoi-v8-detection/pipeline/continuation.py     （diagnose_v84.py を2銘柄で実行した後）
出力:   studies/06-aoi-v8-detection/results/continuation/summary.out、paths.csv、continuation.png
"""
import json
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
import v84  # noqa: E402
from entry_5m_swing import swing_highs  # noqa: E402
from exec_5m import M5  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/continuation"
SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008}
DIAG = {"XAUUSD": "v84_diag_events.csv", "EURUSD": "v84_diag_events_eurusd.csv"}
RAND = 5
NS = (1, 3, 6, 12, 24, 48, 96, 144, 288)                  # 5分〜24時間（5分足の本数）
XS = (0.1, 0.25, 0.5, 1.0)
DELAYS = (0, 12, 24, 48)
K, RR, SIG_WAIT, SIG_HOLD = 3, 1.5, 72, 48
P = v84.PARAMS_V84
lines = []


def say(s=""):
    lines.append(s)
    print(s, flush=True)


def signals(m5, d, spread):
    """向き d の5分足シグナル（スイング k 本を下から上へ終値で抜けた足）と、その成果（コストなし・コスト込みの R）。"""
    H, L_, O, C = m5.al(d)
    n = len(C)
    piv = swing_highs(H, K)
    last = np.full(n, -1)
    pi = np.flatnonzero(piv)
    # 足 j で使える山：p + K <= j - 1 のうち最新
    conf = pi + K + 1
    idx = np.searchsorted(conf, np.arange(n), side="right") - 1
    ok = idx >= 0
    last[ok] = pi[idx[ok]]
    j = np.flatnonzero(ok & (last >= 0))
    j = j[(j >= 1) & (j < n - SIG_HOLD - 1)]
    p = last[j]
    S = H[p]
    sig = (C[j] > S) & (C[j - 1] <= S)
    j, p = j[sig], p[sig]
    # SL：山の次の足から、きっかけの足までの最安値
    sl = np.array([L_[a + 1:b + 1].min() for a, b in zip(p, j)])
    res = {}
    for name, sp in (("net0", 0.0), ("net", spread)):
        adj = sp if d == 1 else 0.0
        ex = 0.0 if d == 1 else -sp
        entry = C[j] + adj
        R = entry - sl
        good = R > 0
        tp = entry + RR * R
        out = np.full(len(j), np.nan)
        done = ~good
        for o in range(1, SIG_HOLD + 1):
            q = j + o
            hit_sl = ~done & (L_[q] + ex <= sl)
            hit_tp = ~done & ~hit_sl & (H[q] + ex >= tp)
            out[hit_sl] = (np.minimum(sl, O[q] + ex)[hit_sl] - entry[hit_sl]) / R[hit_sl]
            out[hit_tp] = RR
            done |= hit_sl | hit_tp
        rest = ~done
        q = j + SIG_HOLD
        out[rest] = (C[q] + ex - entry)[rest] / R[rest]
        res[name] = out
    return pd.DataFrame(dict(j=j, t=m5.t[j], net0=res["net0"], net=res["net"]))


def measure(m5, H, L_, C, tb, Cb, A):
    """向きをそろえた5分足で、1件の測定。tb：1h ブレイク足の始まり。"""
    j0 = int(np.searchsorted(m5.t, tb + 3600))
    if j0 + 300 >= len(C) or j0 < 1:
        return None
    r = {}
    for n in NS:
        r[f"d{n}"] = (C[j0 - 1 + n] - Cb) / A
    hi, lo = H[j0:j0 + 288], L_[j0:j0 + 288]
    for x in XS:
        up, dn = np.flatnonzero(hi >= Cb + x * A), np.flatnonzero(lo <= Cb - x * A)
        a, b = (up[0] if len(up) else 10 ** 6), (dn[0] if len(dn) else 10 ** 6)
        r[f"x{x:g}"] = np.nan if a == b else (1.0 if a < b else -1.0) if min(a, b) < 10 ** 6 else 0.0
        r[f"amb{x:g}"] = float(a == b < 10 ** 6)
    for s in DELAYS:
        for n in (12, 48):
            r[f"s{s}_{n}"] = (C[j0 - 1 + s + n] - C[j0 - 1 + s]) / A
    r["j0"] = j0
    return r


def build(sym, rng):
    m5 = M5(sym)
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    atr = atr_series(bars, 14)
    t1 = np.array([x["t"] for x in bars])
    dt = pd.to_datetime(t1, unit="s", utc=True)
    split = np.array([split_of(bars, i, 24) for i in range(len(bars))])
    E = pd.read_csv(ROOT / "work/aoi_v8" / DIAG[sym])
    evset = {(int(b), 1 if s == "long" else -1) for b, s in zip(E.b, E.dir)}
    rows = []
    # 事象
    for e in E.itertuples():
        rows.append(dict(grp="事象", b=int(e.b), d=1 if e.dir == "long" else -1))
    # ランダム：同じ年・時刻、探索期間、向きは事象と同じ
    pool = pd.DataFrame(dict(b=np.arange(300, len(bars) - 30), year=dt.year[300:len(bars) - 30], hour=dt.hour[300:len(bars) - 30]))
    pool = pool[split[pool.b] == "explore"]
    groups = {k: g.b.to_numpy() for k, g in pool.groupby(["year", "hour"])}
    for r in list(rows):
        g = groups.get((dt[r["b"]].year, dt[r["b"]].hour))
        for b in rng.choice(g, RAND, replace=False):
            rows.append(dict(grp="ランダム", b=int(b), d=r["d"]))
    # ただの高値のブレイク
    O1, C1 = np.array([x["o"] for x in bars]), np.array([x["c"] for x in bars])
    mom = []
    for d in (1, -1):
        M = pd.Series(np.maximum(d * O1, d * C1)).rolling(P["form_min"]).max().shift(1).to_numpy()
        for b in range(300, len(bars) - 30):
            A = atr[b - 1]
            if split[b] == "explore" and A and d * C1[b] > M[b] + P["brk"] * A and (b, d) not in evset:
                mom.append(dict(grp="ただの高値", b=b, d=d))
    take = rng.choice(len(mom), min(len(mom), 5 * len(E)), replace=False)
    rows += [mom[i] for i in sorted(take)]
    al = {d: m5.al(d) for d in (1, -1)}
    recs = []
    for r in rows:
        b, d = r["b"], r["d"]
        A = atr[b - 1]
        if not A:
            continue
        H, L_, _, C = al[d]
        m = measure(m5, H, L_, C, t1[b], d * bars[b]["c"], A)
        if m is None:
            continue
        recs.append(dict(r, sym=sym, atr=A, date=dt[b].strftime("%Y-%m-%d"), year=int(dt[b].year), hour=int(dt[b].hour), **m))
    D = pd.DataFrame(recs)
    # 5分足のシグナル
    sig = {d: signals(m5, d, SPREADS[sym]) for d in (1, -1)}
    S = []
    for r in D.itertuples():
        for same, dd in ((1, r.d), (-1, -r.d)):
            s = sig[dd]
            a, z = np.searchsorted(s.j.to_numpy(), r.j0), np.searchsorted(s.j.to_numpy(), r.j0 + SIG_WAIT)
            for q in range(a, z):
                S.append(dict(grp=r.grp, sym=sym, b=r.b, d=r.d, same=same, date=r.date, year=r.year,
                              net0=s.net0.iat[q], net=s.net.iat[q], wait=(s.j.iat[q] - r.j0 + 1) * 5))
    return D, pd.DataFrame(S)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(LT.SEED)
    parts = [build(s, rng) for s in SPREADS]
    D = pd.concat([p[0] for p in parts], ignore_index=True)
    S = pd.concat([p[1] for p in parts], ignore_index=True).dropna(subset=["net0"])
    D.to_csv(OUT / "paths.csv.gz", index=False, float_format="%.5g")
    S.to_csv(OUT / "signals.csv.gz", index=False, float_format="%.5g")
    GR = ("事象", "ランダム", "ただの高値")
    say("# 1h の確定ブレイクのあと、ブレイク方向に動きやすいか（探索期間のみ）")
    say("向きをそろえた値（ブレイク方向が正）。ATR は 1h の ATR(14)。スプレッドなし（4. のコスト込みを除く）。区間は日単位のブートストラップ 95%。")
    say("件数: " + "  ".join(f"{s}：" + "・".join(f"{g} {int(((D.sym == s) & (D.grp == g)).sum()):,}" for g in GR) for s in SPREADS))

    def cmp(col, title, scope=("XAUUSD", "EURUSD", None)):
        say(f"- {title}")
        for sym in scope:
            X = D if sym is None else D[D.sym == sym]
            e = X[X.grp == "事象"]
            s = f"    - {sym or '2銘柄まとめて'}: 事象 "
            lo, hi = LT.boot_ci(e[col].dropna(), e.dropna(subset=[col]).date, rng, b=2000)
            s += f"{e[col].mean():+.4f}（{lo:+.4f}〜{hi:+.4f}）"
            for g in GR[1:]:
                c = X[X.grp == g].dropna(subset=[col])
                ee = e.dropna(subset=[col])
                dl, dh = LT.boot_diff(ee[col], ee.date, c[col], c.date, rng, b=2000)
                s += f"  ｜{g} {c[col].mean():+.4f}、差 {ee[col].mean() - c[col].mean():+.4f}（{dl:+.4f}〜{dh:+.4f}）"
            say(s)

    say("\n## 1. 方向つきの値動き（ブレイク足の終値から n 分後まで、ATR 単位）")
    for n in NS:
        cmp(f"d{n}", f"{n * 5}分後")
    say("\n## 2. 小さい対称の枠：終値から ±x×ATR のどちらに先に届くか（+1／−1 の平均。0.1 なら「ブレイク方向が先」が 55% のとき +0.10）")
    for x in XS:
        e = D[D.grp == "事象"]
        say(f"- ±{x:g}ATR（同じ5分足で両方に届いて決まらない割合：事象 {e[f'amb{x:g}'].mean():.1%}）")
        for sym in ("XAUUSD", "EURUSD", None):
            X = D if sym is None else D[D.sym == sym]
            ev = X[(X.grp == "事象")].dropna(subset=[f"x{x:g}"])
            lo, hi = LT.boot_ci(ev[f"x{x:g}"], ev.date, rng, b=2000)
            s = f"    - {sym or '2銘柄まとめて'}: 事象 ブレイク方向が先 {(ev[f'x{x:g}'] > 0).mean():.1%}（平均 {ev[f'x{x:g}'].mean():+.3f}、{lo:+.3f}〜{hi:+.3f}、{len(ev):,}件）"
            for g in GR[1:]:
                c = X[X.grp == g].dropna(subset=[f"x{x:g}"])
                dl, dh = LT.boot_diff(ev[f"x{x:g}"], ev.date, c[f"x{x:g}"], c.date, rng, b=2000)
                s += f"  ｜{g} {(c[f'x{x:g}'] > 0).mean():.1%}、差 {ev[f'x{x:g}'].mean() - c[f'x{x:g}'].mean():+.3f}（{dl:+.3f}〜{dh:+.3f}）"
            say(s)
    say("\n## 3. 遅れて始めた値動き（終値から s 分後に始め、さらに 1時間・4時間）")
    for s_ in DELAYS:
        for n in (12, 48):
            cmp(f"s{s_}_{n}", f"{s_ * 5}分後から {n * 5}分間", scope=(None,))
    say("\n## 年ごと（2銘柄まとめた事象。左：4時間後の値動き、右：±0.25ATR の枠。かっこ内はランダム）")
    for sym in SPREADS:
        X = D[D.sym == sym]
        say(f"- {sym}: " + "  ".join(
            f"{y} {g[g.grp == '事象'].d48.mean():+.2f}（{g[g.grp == 'ランダム'].d48.mean():+.2f}）／{g[g.grp == '事象']['x0.25'].mean():+.2f}"
            for y, g in X.groupby("year")))

    say(f"\n## 4. 5分足のシグナル（スイング k={K} を終値で抜けた足、SL＝起点、TP＝{RR}R、4時間で決済。確定から6時間以内の全シグナル）")
    say("1件の事象に複数のシグナルがありうる。区間は日単位。「ブレイク方向」と「逆方向」は同じ時間帯の中のシグナル。")
    for sym in ("XAUUSD", "EURUSD", None):
        X = S if sym is None else S[S.sym == sym]
        say(f"- {sym or '2銘柄まとめて'}:")
        for g in GR:
            for same, nm in ((1, "ブレイク方向（ランダムは事象と同じ向き）"), (-1, "逆方向")):
                x = X[(X.grp == g) & (X.same == same)]
                if len(x) < 50:
                    continue
                lo, hi = LT.boot_ci(x.net0, x.date, rng, b=1000)
                lo1, hi1 = LT.boot_ci(x.net, x.date, rng, b=1000)
                n_ev = x.groupby(["b", "d"]).ngroups
                say(f"    - {g}・{nm}: シグナル {len(x):,}（{n_ev:,}件の時間帯）  勝率 {(x.net0 >= RR - 1e-9).mean():.1%}  "
                    f"コストなし {x.net0.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  コスト込み {x.net.mean():+.3f}（{lo1:+.3f}〜{hi1:+.3f}）")
        e1, r1 = X[(X.grp == "事象") & (X.same == 1)], X[(X.grp == "ランダム") & (X.same == 1)]
        e2 = X[(X.grp == "事象") & (X.same == -1)]
        m1, m2 = X[(X.grp == "ただの高値") & (X.same == 1)], X[(X.grp == "ただの高値") & (X.same == -1)]
        for nm, a, b in (("事象のブレイク方向 − ランダム", e1, r1), ("事象のブレイク方向 − 事象の逆方向", e1, e2),
                         ("事象のブレイク方向 − ただの高値のブレイク方向", e1, m1), ("ただの高値：ブレイク方向 − 逆方向", m1, m2)):
            dl, dh = LT.boot_diff(a.net0, a.date, b.net0, b.date, rng, b=1000)
            say(f"    - {nm}（コストなし）: {a.net0.mean() - b.net0.mean():+.3f}（{dl:+.3f}〜{dh:+.3f}）")
    say("\n### 4'. シグナルの数の偏り（確定から6時間以内。ブレイク方向のシグナル ÷ 両方向のシグナル）")
    for sym in SPREADS:
        X = S[S.sym == sym]
        say(f"- {sym}: " + "  ".join(f"{g} {(X[X.grp == g].same == 1).mean():.1%}" for g in GR))
    say("\n### 4''. 確定からの時間ごと（事象のブレイク方向のシグナル、コストなし。かっこ内はランダム）")
    for a, b in ((0, 60), (60, 180), (180, 360)):
        x = S[(S.grp == "事象") & (S.same == 1) & (S.wait > a) & (S.wait <= b)]
        y = S[(S.grp == "ランダム") & (S.same == 1) & (S.wait > a) & (S.wait <= b)]
        say(f"- {a}〜{b}分: {x.net0.mean():+.3f}（{len(x):,}）（ランダム {y.net0.mean():+.3f}）")
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")
    plot(D, rng)


def plot(D, rng):
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    INK, MUTED, GRID, SURF = "#0b0b0b", "#52514e", "#e8e7e3", "#fcfcfb"
    COL = {"事象": "#2a78d6", "ランダム": "#1baf7a", "ただの高値": "#eb6834"}
    LAB = {"事象": "AOI の確定ブレイク（第8.4版）", "ランダム": "ランダムな足（同じ年・時刻・向き）", "ただの高値": "ただの高値のブレイク"}
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.4), dpi=150, sharey=True, facecolor=SURF)
    xs = np.arange(len(NS))
    for ax, sym in zip(axes, SPREADS):
        ax.set_facecolor(SURF)
        ends = []
        for g in COL:
            X = D[(D.sym == sym) & (D.grp == g)]
            m = [X[f"d{n}"].mean() for n in NS]
            ci = np.array([LT.boot_ci(X[f"d{n}"], X.date, rng, b=500) for n in NS])
            ax.fill_between(xs, ci[:, 0], ci[:, 1], color=COL[g], alpha=0.12, lw=0)
            ax.plot(xs, m, color=COL[g], lw=2, marker="o", ms=5, mec=SURF, mew=1.2, label=LAB[g])
            ends.append([m[-1], m[-1]])
        ends.sort()                                    # 右端の数字が重ならないよう、近いものはずらす
        for i in range(1, len(ends)):
            ends[i][1] = max(ends[i][1], ends[i - 1][1] + 0.035)
        for v, y in ends:
            ax.text(xs[-1] + 0.15, y, f"{v:+.2f}", va="center", fontsize=8.5, color=INK)
        ax.axhline(0, color=MUTED, lw=0.8)
        ax.set_xticks(xs, [f"{n * 5}分" if n < 12 else f"{n // 12}時間" for n in NS], fontsize=8)
        ax.set_xlim(-0.3, len(NS) - 0.2)
        ax.set_title(f"{sym}（探索期間）", fontsize=10, color=INK, loc="left")
        ax.grid(axis="y", color=GRID)
        ax.tick_params(colors=MUTED, labelsize=8, length=0)
        for s_ in ax.spines.values():
            s_.set_visible(False)
        ax.set_xlabel("ブレイク足が閉じてからの時間", fontsize=8.5, color=MUTED)
    axes[0].set_ylabel("ブレイク方向への値動きの平均（ATR、スプレッドなし）", fontsize=9, color=MUTED)
    axes[0].legend(frameon=False, fontsize=8, loc="lower left", labelcolor=INK)
    fig.suptitle("1h の確定ブレイクのあと、ブレイク方向への値動き", fontsize=11, color=INK, x=0.01, ha="left")
    fig.text(0.01, 0.005, "5分足の終値。向きをそろえ、1h の ATR で割った平均。帯は95%区間（日ごとにまとめたブートストラップ）", fontsize=7.5, color=MUTED)
    fig.subplots_adjust(left=0.08, right=0.96, top=0.88, bottom=0.17, wspace=0.05)
    fig.savefig(OUT / "continuation.png", facecolor=SURF)


if __name__ == "__main__":
    main()
