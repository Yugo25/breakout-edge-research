"""RP-010 の集計（計画 §5）。work/rp010/bars_<sym>.csv.gz を読み、T（R6 の確定ブレイク）と対照（C0・C2・C3）の差を出す。
区間：週単位のブロック・ブートストラップ（銘柄×ISO 週をまとめて引き直す。T と C を同じ週でまとめて引く。2,000回、シード 20261205）。
出力：studies/13-rp010-1h-break-bias/results/summary.md、trials.csv（追記）
"""
import csv
import datetime as dt
import gzip
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
SEED = 20261205
NB = 2000
OUT = ROOT / "studies/13-rp010-1h-break-bias/results"


def load():
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp010/bars_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    ts = pd.to_datetime(d["t"] + 3600, unit="s")                     # 確定の時刻
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["era"] = np.where(ts.dt.year <= 2022, "2015〜2022", "2025〜2026")
    return d


def boot_diff(T, C, y, rng, cuts=None, nb=None):
    """差（T − C）と、週単位ブロック・ブートストラップの 95%・97.5% 区間。cuts があれば x_body の層で C を T にそろえる。"""
    T, C = T[~T[y].isna()], C[~C[y].isna()]
    keys = pd.Index(sorted(set(T["week"]) | set(C["week"])))
    K = 1 if cuts is None else len(cuts) + 1
    sT = np.zeros(len(T), int) if cuts is None else np.searchsorted(cuts, T["x_body"].values)
    sC = np.zeros(len(C), int) if cuts is None else np.searchsorted(cuts, C["x_body"].values)
    iT, iC = keys.get_indexer(T["week"]), keys.get_indexer(C["week"])
    nk = len(keys)
    ST, NT, SC, NC = (np.zeros((nk, K)) for _ in range(4))
    np.add.at(ST, (iT, sT), T[y].values)
    np.add.at(NT, (iT, sT), 1)
    np.add.at(SC, (iC, sC), C[y].values)
    np.add.at(NC, (iC, sC), 1)

    def stat(st, nt, sc, nc):
        ntk, nck = nt.sum(0), nc.sum(0)
        mT, mC = st.sum(0) / np.maximum(ntk, 1), sc.sum(0) / np.maximum(nck, 1)
        w = ntk / ntk.sum()
        ok = nck > 0
        mc = (w[ok] * mC[ok]).sum() / w[ok].sum()
        return float((w * mT).sum() - mc), float((w * mT).sum()), float(mc)

    est = stat(ST, NT, SC, NC)
    pick = rng.integers(0, nk, (nb or NB, nk))
    bs = np.array([stat(ST[p], NT[p], SC[p], NC[p])[0] for p in pick])
    return dict(d=est[0], mT=est[1], mC=est[2], nT=len(T), nC=len(C),
                ci95=np.percentile(bs, [2.5, 97.5]), ci975=np.percentile(bs, [1.25, 98.75]), bs=bs)


def fmt(r, y, both=False):
    if y == "r24":
        v = lambda x: f"{x:+.3f}A"  # noqa: E731
        ci = lambda c: f"{c[0]:+.3f}〜{c[1]:+.3f}"  # noqa: E731
        dd = f"{r['d']:+.3f}A"
    else:
        v = lambda x: f"{100 * x:.1f}%"  # noqa: E731
        ci = lambda c: f"{100 * c[0]:+.1f}〜{100 * c[1]:+.1f}pt"  # noqa: E731
        dd = f"{100 * r['d']:+.1f}pt"
    s = f"{v(r['mT'])}（{r['nT']:,}） | {v(r['mC'])}（{r['nC']:,}） | {dd} | {ci(r['ci95'])}"
    return s + (f" | {ci(r['ci975'])}" if both else "")


def main():
    d = load()
    rng = np.random.default_rng(SEED)
    T = d[d.r6 == 1]
    N = d[d.r6 == 0]
    C0, C2, C3 = N, N[N.prev_up == 1], N[N.don20 == 1]
    cuts = np.percentile(T["x_body"], [20, 40, 60, 80])
    trials = []
    L = ["# RP-010 の結果：R6 の 1h の確定ブレイクのあとの値動きを、ブレイクのない 1h 足と比べる（1h 足だけ）", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/13-rp010-1h-break-bias/plan.md`（結果を見る前にコミット、`3b686ed`）。",
         "期間：探索期間（2015〜2022年、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy 1h）、SPXUSD（HistData から組み立てた 1h）。スプレッドは含めない。",
         "Y1：+1A と −1A のどちらが先か（24本以内、同じ足で両方・届かないは除く）。Y2：+2A と −1A。R24：24本後の終値までの動き（÷A）。",
         "区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261205）。主の判定は 97.5% 区間（比較2つのボンフェローニ）。", "",
         "対照：C0＝ブレイクのないすべての足×買い・売り。C2＝その向きに閉じた足（終値が前の足の終値より先）を、実体（÷A）の層で T にそろえたもの"
         f"（層の境目：T の五分位 {', '.join(f'{c:.2f}' for c in cuts)}）。C3＝終値が手前20本の最高値（売りは最安値）を越えた足。", "",
         "## 1. 件数", "", "| 銘柄 | T（R6 のブレイク） | C0 | C2 | C3 | 参考：v1.7 のブレイク |", "|---|---|---|---|---|---|"]
    for s in SYMS + ["合計"]:
        m = (d.sym == s) | (s == "合計")
        L.append(f"| {s} | {int((m & (d.r6 == 1)).sum()):,} | {int((m & (d.r6 == 0)).sum()):,} | {int((m & (d.r6 == 0) & (d.prev_up == 1)).sum()):,} | "
                 f"{int((m & (d.r6 == 0) & (d.don20 == 1)).sum()):,} | {int((m & (d.v17 == 1)).sum()):,} |")

    L += ["", "## 2. 主の比較（Y1、3銘柄を合わせて）", "", "| 比較 | T | 対照 | 差 | 95% 区間 | 97.5% 区間 | 判定 |", "|---|---|---|---|---|---|---|"]
    for nm, C, cu in (("Δ0＝T − C0（Q1：偏りがあるか）", C0, None), ("Δ2＝T − C2（Q2：強い足を超える上乗せがあるか）", C2, cuts)):
        r = boot_diff(T, C, "y1", rng, cu)
        j = "0 を含まない" if (r["ci975"][0] > 0 or r["ci975"][1] < 0) else "0 を含む"
        L.append(f"| {nm} | {fmt(r, 'y1', True)} | {j} |")
        trials.append(("R6", nm[:2], "y1", "合計", "", r))

    L += ["", "## 3. 副：成果と対照を変える（3銘柄合計）", "", "| 成果 | 対照 | T | 対照 | 差 | 95% 区間 |", "|---|---|---|---|---|---|"]
    for y in ("y1", "y2", "r24"):
        for nm, C, cu in (("C0", C0, None), ("C2", C2, cuts), ("C3", C3, None)):
            if y == "y1" and nm != "C3":
                continue
            r = boot_diff(T, C, y, rng, cu)
            L.append(f"| {y} | {nm} | {fmt(r, y)} |")
            trials.append(("R6", nm, y, "合計", "", r))

    L += ["", "## 4. 銘柄・期間・時間帯ごと（Y1）", "", "| 区分 | 対照 | T | 対照 | 差 | 95% 区間 |", "|---|---|---|---|---|---|"]
    groups = [(s, d.sym == s) for s in SYMS] + [(e, d.era == e) for e in ("2015〜2022", "2025〜2026")] + [("NY 12〜17時の確定を除く", d.nyblk == 0)]
    for nm, m in groups:
        for cn, cond, cu in (("C0", d.r6 == 0, None), ("C2", (d.r6 == 0) & (d.prev_up == 1), cuts)):
            r = boot_diff(d[m & (d.r6 == 1)], d[m & cond], "y1", rng, cu)
            L.append(f"| {nm} | {cn} | {fmt(r, 'y1')} |")
            trials.append(("R6", cn, "y1", nm, "", r))

    L += ["", "## 5. 参考：v1.7 の検出で同じ比較（Y1、対照は v1.7 のブレイクでない足）", "", "| 比較 | T | 対照 | 差 | 95% 区間 |", "|---|---|---|---|---|"]
    T7, N7 = d[d.v17 == 1], d[d.v17 == 0]
    cuts7 = np.percentile(T7["x_body"], [20, 40, 60, 80])
    for nm, C, cu in (("v1.7 − C0", N7, None), ("v1.7 − C2", N7[N7.prev_up == 1], cuts7), ("v1.7 − C3", N7[N7.don20 == 1], None)):
        r = boot_diff(T7, C, "y1", rng, cu)
        L.append(f"| {nm} | {fmt(r, 'y1')} |")
        trials.append(("v1.7", nm[-2:], "y1", "合計", "", r))

    L += ["", "## 6. 実体の層ごと（Y1、C2 の中身）", "", "| 層（実体 ÷A） | T：件数・Y1 | C2：件数・Y1 | C3：件数・Y1 |", "|---|---|---|---|"]
    edges = [-np.inf] + list(cuts) + [np.inf]
    sT, s2, s3 = (np.searchsorted(cuts, x["x_body"].values) for x in (T, C2, C3))
    for k in range(5):
        a, b, c = T[sT == k].y1.dropna(), C2[s2 == k].y1.dropna(), C3[s3 == k].y1.dropna()
        L.append(f"| {edges[k]:.2f}〜{edges[k + 1]:.2f} | {len(a):,}・{100 * a.mean():.1f}% | {len(b):,}・{100 * b.mean():.1f}% | {len(c):,}・{100 * c.mean():.1f}% |")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    tp = OUT / "trials.csv"
    new = not tp.exists()
    with open(tp, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["date", "split", "detector", "control", "outcome", "subset", "nT", "nC", "mean_T", "mean_C", "diff", "lo95", "hi95"])
        for det, cn, y, sub, _, r in trials:
            w.writerow([dt.date.today().isoformat(), "explore", det, cn, y, sub, r["nT"], r["nC"], f"{r['mT']:.4f}", f"{r['mC']:.4f}",
                        f"{r['d']:.4f}", f"{r['ci95'][0]:.4f}", f"{r['ci95'][1]:.4f}"])


if __name__ == "__main__":
    main()
