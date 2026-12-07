"""RP-012 の集計（計画 §5・§6）。work/rp012/out_<sym>.csv.gz・pen_<sym>.csv.gz を読む。
区間：銘柄×ISO 週のブロック・ブートストラップ（2,000回、シード 20261206。RP-010 の boot_diff）。
出力：studies/15-rp012-sweep-reversal/results/summary.md・trials.csv
"""
import csv
import datetime as dt
import gzip
import importlib.util
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
_s = importlib.util.spec_from_file_location("rp010_an", ROOT / "studies/13-rp010-1h-break-bias/pipeline/analyze.py")
R10 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R10)

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
KS, HS, OFFS, MOVES = (0.25, 0.5, 0.7, 1.0), (60, 120), (0, 15, 30), (5, 15, 30, 60, 120)
MAIN = "z_0.7_120_0"
NB = 2000
SPREAD = {"XAUUSD": 0.35, "EURUSD": 0.00008, "SPXUSD": 0.5}      # 規則書 §2
OUT = ROOT / "studies/15-rp012-sweep-reversal/results"
TODAY = "2026-12-06"


def load():
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp012/out_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["era"] = np.where(ts.dt.year <= 2022, "2015〜2022", "2025〜2026")
    pen = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp012/pen_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    return d, pen


def main():
    d, pen = load()
    rng = np.random.default_rng(20261206)
    S, Cs, C0, ACC = (d[d.set == k] for k in ("S", "Cs", "C0", "ACC"))
    trials = []
    L = ["# RP-012 の結果：EQ の刈り取りの確定から、逆向きに動きやすいか（探索期間）", "",
         f"作成：{TODAY}。計画：`studies/15-rp012-sweep-reversal/plan.md`（結果を見る前にコミット、`52c84ee`）。",
         "期間：探索期間（2015〜2022、2025-01〜2026-04-27、2026-09-01〜11-15）。銘柄：XAUUSD・EURUSD（Dukascopy）、SPXUSD（HistData）。スプレッドは Z に含めない。",
         "Z_k_h_o：事象の足 q の確定から o 分後の1分足の始値を起点に、h 分以内に、事象の向きに +kA と逆に −kA（A＝1h の ATR）のどちらが先か。偏りがなければ 50%。",
         "S＝EQ の刈り（越えて、3本以内に内側で閉じた。向きは越えと逆）、Cs＝ふつうの20本の高値・安値の刈り、C0＝すべての足×両方の向き、ACC＝EQ の定着（4本とも外。越えた向き）。",
         "区間：銘柄×週のブロック・ブートストラップ（2,000回、シード 20261206）。", ""]

    def cmp(T, C, label, ctrl, y=MAIN, sub="合計"):
        r = R10.boot_diff(T, C, y, rng, nb=NB)
        trials.append(dict(date=TODAY, split="explore", control=ctrl, outcome=y, subset=f"{label}/{sub}", nT=r["nT"], nC=r["nC"],
                           mean_T=round(r["mT"], 4), mean_C=round(r["mC"], 4), diff=round(r["d"], 4),
                           lo95=round(r["ci95"][0], 4), hi95=round(r["ci95"][1], 4)))
        return r

    def pct(r, both=False):
        s = (f"{100 * r['mT']:.1f}%（{r['nT']:,}） | {100 * r['mC']:.1f}% | {100 * r['d']:+.1f}pt | "
             f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f}")
        if both:
            s += f" | {100 * r['ci975'][0]:+.1f}〜{100 * r['ci975'][1]:+.1f}"
        return s

    # §1 結末の割合
    L += ["## 1. 越えの結末（探索期間、線ごとの最初の越え）", "",
          "| | 越え | 刈り（ヒゲ） | 刈り（失敗） | 定着 |", "|---|---|---|---|---|"]
    for name, g in [("合計", pen)] + [(s, pen[pen.sym == s]) for s in SYMS] + [("足 p が R6 の確定ブレイク", pen[pen.r6brk == 1])]:
        vc = g.kind.value_counts()
        n = len(g)
        L.append(f"| {name} | {n:,} | " + " | ".join(f"{vc.get(k, 0):,}（{100 * vc.get(k, 0) / n:.0f}%）" for k in ("wick", "fail", "accept")) + " |")
    b = pen[pen.r6brk == 1]
    L += ["", f"R6 の確定ブレイク（{len(b):,}件）のうち、3本以内に線の内側で閉じたのは {100 * (b.kind == 'fail').mean():.1f}%。", ""]

    # 判定から外れた割合
    L += ["## 2. 件数と、判定から外れた割合（主の Z：±0.7A・120分・確定の時点）", "", "| | S | Cs | C0 | ACC |", "|---|---|---|---|---|"]
    L.append("| 事象（足×向き） | " + " | ".join(f"{len(x):,}" for x in (S, Cs, C0, ACC)) + " |")
    L.append("| 起点の1分足がない | " + " | ".join(f"{100 * (x.ok_0 == 0).mean():.1f}%" for x in (S, Cs, C0, ACC)) + " |")
    L.append("| どちらにも届かない・同じ足で両方 | " + " | ".join(f"{100 * (x.ok_0.eq(1) & x[MAIN].isna()).mean():.1f}%" for x in (S, Cs, C0, ACC)) + " |")
    L.append("")

    # §3 主の比較
    r0 = cmp(S, C0, "S", "C0")
    rs = cmp(S, Cs, "S", "Cs")
    def verdict(r):
        return "0 を含まない" if (r["ci975"][0] > 0 or r["ci975"][1] < 0) else "0 を含む"
    L += ["## 3. 主の比較（Z：±0.7A・120分・確定の時点、3銘柄合計。判定は 97.5% 区間）", "",
          "| 比較 | S | 対照 | 差 | 95% 区間 | 97.5% 区間 | 判定 |", "|---|---|---|---|---|---|---|",
          f"| Δ0＝S − C0 | {pct(r0, True)} | {verdict(r0)} |",
          f"| Δs＝S − Cs | {pct(rs, True)} | {verdict(rs)} |", ""]
    rc = cmp(Cs, C0, "Cs", "C0")
    L += [f"参考：Cs − C0 ＝ {100 * rc['d']:+.1f}pt（{100 * rc['ci95'][0]:+.1f}〜{100 * rc['ci95'][1]:+.1f}）、Cs {100 * rc['mT']:.1f}%（{rc['nT']:,}）。", ""]

    # §4 種類・条件
    q1, q2 = np.quantile(S.depth, [1 / 3, 2 / 3])
    b1, b2 = np.quantile(S.back, [1 / 3, 2 / 3])
    L += ["## 4. S の中で分ける（記述。判定には使わない）", "",
          f"三分位の境目（S の事象の特徴から。成果は使わない）：深さ {q1:.3f}・{q2:.3f}A、戻りの強さ {b1:.3f}・{b2:.3f}A。", "",
          "| 条件 | 区切り | S | C0 | 差 S−C0 | 95% 区間 | Cs（同じ区切り） | 差 S−Cs | 95% 区間 |", "|---|---|---|---|---|---|---|---|---|"]
    def cut3(x, a, b_):
        return np.where(x < a, "低", np.where(x < b_, "中", "高"))
    feats = [
        ("F2 種類", lambda x: x.kind.map({"wick": "ヒゲ", "fail": "失敗"}).values),
        ("F1 越えた深さ", lambda x: cut3(x.depth.values, q1, q2)),
        ("F3 戻りの強さ", lambda x: cut3(x.back.values, b1, b2)),
        ("F4 これまでの突き", lambda x: np.where(x.pokes.fillna(0) > 0, "あり", "なし")),
        ("F5 確定（UTC）", lambda x: pd.cut(x.utc_close, [-1, 6, 12, 16, 23], labels=["0〜6時", "7〜12時", "13〜16時", "17〜23時"]).astype(str).values),
        ("F6 足 p が R6 の確定ブレイク", lambda x: np.where(x.r6brk == 1, "はい", "いいえ")),
    ]
    for name, f in feats:
        gs = f(S)
        gc = f(Cs) if name not in ("F4 これまでの突き", "F6 足 p が R6 の確定ブレイク") else None
        for lev in sorted(set(gs)):
            T = S[gs == lev]
            a = cmp(T, C0, "S", "C0", sub=f"{name}={lev}")
            if gc is not None:
                bb = cmp(T, Cs[gc == lev], "S", "Cs同区切り", sub=f"{name}={lev}")
                cs_txt = f"{100 * bb['mC']:.1f}% | {100 * bb['d']:+.1f}pt | {100 * bb['ci95'][0]:+.1f}〜{100 * bb['ci95'][1]:+.1f}"
            else:
                bb = cmp(T, Cs, "S", "Cs", sub=f"{name}={lev}")
                cs_txt = f"{100 * bb['mC']:.1f}%（全体） | {100 * bb['d']:+.1f}pt | {100 * bb['ci95'][0]:+.1f}〜{100 * bb['ci95'][1]:+.1f}"
            L.append(f"| {name} | {lev} | {100 * a['mT']:.1f}%（{a['nT']:,}） | {100 * a['mC']:.1f}% | {100 * a['d']:+.1f}pt | "
                     f"{100 * a['ci95'][0]:+.1f}〜{100 * a['ci95'][1]:+.1f} | {cs_txt} |")
    L += ["", "F4・F6 は Cs に当たる区切りがないので、Cs 全体と比べた。", ""]

    # §5 銘柄・期間・時間帯
    L += ["## 5. 銘柄・期間ごと（主の Z）", "",
          "| 区切り | S | C0 | 差 S−C0 | 95% 区間 | Cs | 差 S−Cs | 95% 区間 |", "|---|---|---|---|---|---|---|---|"]
    subs = [(s, lambda x, s=s: x.sym == s) for s in SYMS] + [(e, lambda x, e=e: x.era == e) for e in ("2015〜2022", "2025〜2026")] + \
           [("NY 12〜17時の確定を除く", lambda x: x.nyblk == 0)]
    for name, f in subs:
        a = cmp(S[f(S)], C0[f(C0)], "S", "C0", sub=name)
        bb = cmp(S[f(S)], Cs[f(Cs)], "S", "Cs", sub=name)
        L.append(f"| {name} | {100 * a['mT']:.1f}%（{a['nT']:,}） | {100 * a['mC']:.1f}% | {100 * a['d']:+.1f}pt | {100 * a['ci95'][0]:+.1f}〜{100 * a['ci95'][1]:+.1f} | "
                 f"{100 * bb['mC']:.1f}% | {100 * bb['d']:+.1f}pt | {100 * bb['ci95'][0]:+.1f}〜{100 * bb['ci95'][1]:+.1f} |")
    L.append("")

    # §6 格子
    L += ["## 6. 格子（k × 時間 × 起点、3銘柄合計。24通りを見ているので、どれかが 0 を含まないのは偶然でも起こる）", "",
          "| 起点 | 時間 | k | S | 差 S−C0 | 95% 区間 | Cs | 差 S−Cs | 95% 区間 |", "|---|---|---|---|---|---|---|---|---|"]
    n_ok = 0
    for off in OFFS:
        for h in HS:
            for k in KS:
                y = f"z_{k}_{h}_{off}"
                a = cmp(S, C0, "S", "C0", y=y)
                bb = cmp(S, Cs, "S", "Cs", y=y)
                n_ok += int(a["ci95"][0] > 0 or a["ci95"][1] < 0)
                L.append(f"| +{off}分 | {h}分 | {k} | {100 * a['mT']:.1f}%（{a['nT']:,}） | {100 * a['d']:+.1f}pt | {100 * a['ci95'][0]:+.1f}〜{100 * a['ci95'][1]:+.1f} | "
                         f"{100 * bb['mC']:.1f}% | {100 * bb['d']:+.1f}pt | {100 * bb['ci95'][0]:+.1f}〜{100 * bb['ci95'][1]:+.1f} |")
    L += ["", f"S − C0 の 95% 区間が 0 を含まない組み合わせ：{n_ok}／24。", ""]

    # §7 Y1・平均の動き
    L += ["## 7. Y1（1h 足で ±1A、24本以内）と、平均の動き（事象の向き、÷A）", "",
          "| 物差し | S | C0 | 差 S−C0 | 95% 区間 | Cs | 差 S−Cs | 95% 区間 |", "|---|---|---|---|---|---|---|---|"]
    for y, isp in [("y1", True)] + [(f"m_{mm}", False) for mm in MOVES]:
        a = cmp(S, C0, "S", "C0", y=y)
        bb = cmp(S, Cs, "S", "Cs", y=y)
        if isp:
            L.append(f"| Y1 | {100 * a['mT']:.1f}%（{a['nT']:,}） | {100 * a['mC']:.1f}% | {100 * a['d']:+.1f}pt | {100 * a['ci95'][0]:+.1f}〜{100 * a['ci95'][1]:+.1f} | "
                     f"{100 * bb['mC']:.1f}% | {100 * bb['d']:+.1f}pt | {100 * bb['ci95'][0]:+.1f}〜{100 * bb['ci95'][1]:+.1f} |")
        else:
            L.append(f"| {y[2:]}分 | {a['mT']:+.3f}A（{a['nT']:,}） | {a['mC']:+.3f}A | {a['d']:+.3f}A | {a['ci95'][0]:+.3f}〜{a['ci95'][1]:+.3f} | "
                     f"{bb['mC']:+.3f}A | {bb['d']:+.3f}A | {bb['ci95'][0]:+.3f}〜{bb['ci95'][1]:+.3f} |")
    L.append("")

    # §8 定着
    L += ["## 8. 定着（4本とも外で閉じた）のあと、越えた向き（記述）", "",
          "| 区切り | ACC | C0 | 差 | 95% 区間 |", "|---|---|---|---|---|"]
    for name, f in [("合計", lambda x: x.sym.notna())] + [(s, lambda x, s=s: x.sym == s) for s in SYMS]:
        a = cmp(ACC[f(ACC)], C0[f(C0)], "ACC", "C0", sub=name)
        L.append(f"| {name} | {100 * a['mT']:.1f}%（{a['nT']:,}） | {100 * a['mC']:.1f}% | {100 * a['d']:+.1f}pt | {100 * a['ci95'][0]:+.1f}〜{100 * a['ci95'][1]:+.1f} |")
    L.append("")

    # §9 コスト
    L += ["## 9. コストとの比べ（主の Z、k＝0.7。δ̂＝2k(Z − 0.5)、c＝スプレッド÷A の中央値。どちらも ATR 単位）", "",
          "| 銘柄 | S の Z | δ̂ | c | δ̂ − c |", "|---|---|---|---|---|"]
    for s in SYMS:
        x = S[(S.sym == s) & S[MAIN].notna()]
        z = x[MAIN].mean()
        dh = 2 * 0.7 * (z - 0.5)
        c = float(np.median(SPREAD[s] / S[S.sym == s].A))
        L.append(f"| {s} | {100 * z:.1f}%（{len(x):,}） | {dh:+.3f} | {c:.3f} | {dh - c:+.3f} |")
    L.append("")

    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.md").write_text("\n".join(L) + "\n")
    with open(OUT / "trials.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(trials[0]))
        w.writeheader()
        w.writerows(trials)
    print("\n".join(L[:60]))


if __name__ == "__main__":
    main()
