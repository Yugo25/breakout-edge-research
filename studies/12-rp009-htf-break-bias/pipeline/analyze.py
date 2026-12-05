"""RP-009 の集計（計画 §5）。work/rp009/events_<sym>.csv.gz を読み、T と対照（C0・C1・C2）の差を出す。
区間：日単位のブロック・ブートストラップ（銘柄×日をまとめて引き直す。T と C の取引を同じ日でまとめて引く。2,000回、シード 20261204）。
出力：studies/12-rp009-htf-break-bias/results/summary.md、trials.csv（追記）
"""
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import EXECS, SPREADS  # noqa: E402

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
SEED = 20261204
NB = 2000
OUT = ROOT / "studies/12-rp009-htf-break-bias/results"


def load():
    d = pd.concat([pd.read_csv(ROOT / f"work/rp009/events_{s}.csv.gz") for s in SYMS], ignore_index=True)
    d["skip"] = d["skip"].fillna("")
    d["day"] = d["sym"] + pd.to_datetime(d["t0"], unit="s").dt.strftime("%Y-%m-%d")
    d["era"] = np.where(pd.to_datetime(d["t0"], unit="s").dt.year <= 2022, "2015〜2022", "2025〜2026")
    d["gross"] = d["net"] + d["spread_r"]
    return d


def strata(T, C, cuts):
    """層の番号（0〜4）。cuts は T の起点の x_body の五分位の境目。"""
    return np.searchsorted(cuts, T["x_body"].values), np.searchsorted(cuts, C["x_body"].values)


def boot_diff(T, C, y, rng, sT=None, sC=None):
    """差（T の平均 − C の平均）と、日単位ブロック・ブートストラップの 95%・97.5% 区間。
    sT・sC があれば層ごとの差を T の件数の割合で重みづける（C2）。"""
    if sT is not None and (T[y].isna().any() or C[y].isna().any()):
        raise ValueError("層を使うときは、欠けた値を先に除いてから渡す")
    T = T[~T[y].isna()]
    C = C[~C[y].isna()]
    days = pd.Index(sorted(set(T["day"]) | set(C["day"])))
    K = 1 if sT is None else 5
    sT_ = np.zeros(len(T), int) if sT is None else sT[: len(T)]
    sC_ = np.zeros(len(C), int) if sC is None else sC[: len(C)]
    iT, iC = days.get_indexer(T["day"]), days.get_indexer(C["day"])
    nd = len(days)
    ST, NT, SC, NC = (np.zeros((nd, K)) for _ in range(4))
    np.add.at(ST, (iT, sT_), T[y].values)
    np.add.at(NT, (iT, sT_), 1)
    np.add.at(SC, (iC, sC_), C[y].values)
    np.add.at(NC, (iC, sC_), 1)

    def stat(st, nt, sc, nc):
        nt_k, nc_k = nt.sum(0), nc.sum(0)
        mT, mC = st.sum(0) / np.maximum(nt_k, 1), sc.sum(0) / np.maximum(nc_k, 1)
        w = nt_k / nt_k.sum()
        ok = nc_k > 0
        return float((w[ok] * (mT[ok] - mC[ok])).sum() / w[ok].sum()), float((w * mT).sum()), float((w[ok] * mC[ok]).sum() / w[ok].sum())

    est = stat(ST, NT, SC, NC)
    pick = rng.integers(0, nd, (NB, nd))
    bs = np.array([stat(ST[p], NT[p], SC[p], NC[p])[0] for p in pick])
    return dict(d=est[0], mT=est[1], mC=est[2], nT=len(T), nC=len(C),
                ci95=np.percentile(bs, [2.5, 97.5]), ci975=np.percentile(bs, [1.25, 98.75]))


def f(v, pct=False):
    return f"{100 * v:.1f}%" if pct else f"{v:+.3f}"


def main():
    d = load()
    rng = np.random.default_rng(SEED)
    starts_T = d[(d.cond == "T") & (d.exec == "eq17")]
    cuts = np.percentile(starts_T["x_body"], [20, 40, 60, 80])
    L = ["# RP-009 の結果：1h の EQ ブレイクの直後（T）と、ブレイクのない 1h 足の確定（C）で、同じ1分足の執行を比べる", "",
         f"作成：{dt.date.today().isoformat()}。計画：`studies/12-rp009-htf-break-bias/plan.md`（結果を見る前にコミット、`91f00d6`）。",
         "期間：探索期間（2015〜2022年、2025-01〜2026-04-27、2026-09-01〜11-15）のうち1分足のある範囲。銘柄：XAUUSD・EURUSD（Dukascopy）、SPXUSD（HistData）。"
         "スプレッド：" + "、".join(f"{k} {v:g}" for k, v in SPREADS.items()) + "。",
         "区間：銘柄×日のブロック・ブートストラップ（2,000回、シード 20261204）。判定は 97.5% 区間（執行2つのボンフェローニ）。", "",
         "対照：C0＝R6 の確定ブレイクが起きていない、すべての 1h 足の確定（買い・売り）。C1＝C0 から、手前6本以内に同じ向きのブレイクがあったものを除く。"
         f"C2＝C0 のうち終値が前の足の終値よりその向きに先の足を、足の実体（向きをそろえ ÷ATR）の層で T にそろえたもの（層の境目：T の起点の五分位 {', '.join(f'{c:.2f}' for c in cuts)}）。", ""]

    # 1) 起点・取引の数
    L += ["## 1. 起点と取引の数", "", "| 銘柄 | 執行 | T の起点 | T の取引（割合） | C0 の起点 | C0 の取引（割合） |", "|---|---|---|---|---|---|"]
    for sym in SYMS + ["合計"]:
        for ex in EXECS:
            g = d[(d.exec == ex) & ((d.sym == sym) | (sym == "合計"))]
            gt, gc = g[g.cond == "T"], g[g.cond == "C"]
            nt, nc = (gt.skip == "").sum(), (gc.skip == "").sum()
            L.append(f"| {sym} | {ex} | {len(gt):,} | {nt:,}（{100 * nt / len(gt):.1f}%） | {len(gc):,} | {nc:,}（{100 * nc / len(gc):.1f}%） |")
    L += ["", "取引にならなかった理由（合計）：", "", "| 執行 | 条件 | 時間帯 | 窓 | 否定 | 構造なし | 急変 | SL近すぎ | RR不足 |", "|---|---|---|---|---|---|---|---|---|"]
    for ex in EXECS:
        for c in ("T", "C"):
            g = d[(d.exec == ex) & (d.cond == c)]
            vc = g.skip.value_counts()
            L.append(f"| {ex} | {c} | " + " | ".join(f"{100 * vc.get(k, 0) / len(g):.1f}%" for k in ("時間帯", "窓", "否定", "構造なし", "急変", "SL近すぎ", "RR不足")) + " |")

    # 2) 主の比較
    tr = d[d.skip == ""]
    trials = []
    L += ["", "## 2. 主の比較：T − C0（3銘柄を合わせて）", "",
          "| 執行 | 成果 | T（取引） | C0（取引） | 差 T−C0 | 95% 区間 | 97.5% 区間 | 判定 |", "|---|---|---|---|---|---|---|---|"]
    for ex in EXECS:
        T, C = tr[(tr.exec == ex) & (tr.cond == "T")], tr[(tr.exec == ex) & (tr.cond == "C")]
        for y, lab in (("net", "Y_net（主）"), ("gross", "Y_gross"), ("ydir", "Y_dir")):
            r = boot_diff(T, C, y, rng)
            pct = y == "ydir"
            judge = ("0 を含まない" if (r["ci975"][0] > 0 or r["ci975"][1] < 0) else "0 を含む") if y == "net" else ""
            dd = (f"{100 * r['d']:+.1f}pt" if pct else f"{r['d']:+.3f}R")
            ci = lambda c: (f"{100 * c[0]:+.1f}〜{100 * c[1]:+.1f}pt" if pct else f"{c[0]:+.3f}〜{c[1]:+.3f}")  # noqa: E731
            L.append(f"| {ex} | {lab} | {f(r['mT'], pct)}（{r['nT']:,}） | {f(r['mC'], pct)}（{r['nC']:,}） | {dd} | {ci(r['ci95'])} | {ci(r['ci975'])} | {judge} |")
            trials.append((ex, "C0", y, "合計", r))

    # 3) 副：対照を変える
    L += ["", "## 3. 対照を変える（Y_net と Y_dir、3銘柄を合わせて）", "",
          "| 執行 | 対照 | 成果 | T | 対照（取引） | 差 | 95% 区間 |", "|---|---|---|---|---|---|---|"]
    for ex in EXECS:
        T = tr[(tr.exec == ex) & (tr.cond == "T")]
        C0 = tr[(tr.exec == ex) & (tr.cond == "C")]
        C1 = C0[C0.recent_brk == 0]
        C2 = C0[C0.prev_up == 1]
        for nm, C, strat in (("C1", C1, False), ("C2", C2, True)):
            for y in ("net", "ydir"):
                Ty, Cy = T[~T[y].isna()], C[~C[y].isna()]
                sT, sC = strata(Ty, Cy, cuts) if strat else (None, None)
                r = boot_diff(Ty, Cy, y, rng, sT, sC)
                pct = y == "ydir"
                L.append(f"| {ex} | {nm} | {y} | {f(r['mT'], pct)} | {f(r['mC'], pct)}（{r['nC']:,}） | "
                         + (f"{100 * r['d']:+.1f}pt | {100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}pt |" if pct else f"{r['d']:+.3f}R | {r['ci95'][0]:+.3f}〜{r['ci95'][1]:+.3f} |"))
                trials.append((ex, nm, y, "合計", r))

    # 4) 銘柄ごと・期間ごと
    L += ["", "## 4. 銘柄ごと・期間ごと（Y_net、対照 C0）", "",
          "| 執行 | 区分 | T：取引・平均 | C0：取引・平均 | 差 | 95% 区間 | Y_dir：T | C0 |", "|---|---|---|---|---|---|---|---|"]
    for ex in EXECS:
        for key, col in [(s, "sym") for s in SYMS] + [(e, "era") for e in ("2015〜2022", "2025〜2026")]:
            g = tr[(tr.exec == ex) & (tr[col] == key)]
            T, C = g[g.cond == "T"], g[g.cond == "C"]
            r = boot_diff(T, C, "net", rng)
            yT, yC = T.ydir.mean(), C.ydir.mean()
            L.append(f"| {ex} | {key} | {r['nT']}・{r['mT']:+.3f} | {r['nC']:,}・{r['mC']:+.3f} | {r['d']:+.3f}R | {r['ci95'][0]:+.3f}〜{r['ci95'][1]:+.3f} | {100 * yT:.1f}% | {100 * yC:.1f}% |")
            if col == "sym":
                trials.append((ex, "C0", "net", key, r))

    # 5) 層ごと（C2 の中身）
    L += ["", "## 5. 足の実体の層ごと（C2 の中身、Y_net）", "", "| 執行 | 層（実体 ÷ATR） | T：取引・平均 | C2：取引・平均 |", "|---|---|---|---|"]
    edges = [-np.inf] + list(cuts) + [np.inf]
    for ex in EXECS:
        T = tr[(tr.exec == ex) & (tr.cond == "T")]
        C2 = tr[(tr.exec == ex) & (tr.cond == "C") & (tr.prev_up == 1)]
        sT, sC = strata(T, C2, cuts)
        for k in range(5):
            a, b = T[sT == k], C2[sC == k]
            L.append(f"| {ex} | {edges[k]:.2f}〜{edges[k + 1]:.2f} | {len(a)}・{a.net.mean():+.3f} | {len(b):,}・{b.net.mean():+.3f} |")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))
    tp = OUT / "trials.csv"
    new = not tp.exists()
    with open(tp, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["date", "split", "exec", "exec_params", "control", "outcome", "sym", "nT", "nC", "mean_T", "mean_C", "diff", "lo95", "hi95"])
        for ex, nm, y, sym, r in trials:
            w.writerow([dt.date.today().isoformat(), "explore", ex, json.dumps({k: v for k, v in EXECS[ex].items()}, sort_keys=True, ensure_ascii=False),
                        nm, y, sym, r["nT"], r["nC"], f"{r['mT']:.4f}", f"{r['mC']:.4f}", f"{r['d']:.4f}", f"{r['ci95'][0]:.4f}", f"{r['ci95'][1]:.4f}"])


if __name__ == "__main__":
    main()
