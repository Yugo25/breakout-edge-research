"""R6 の 2つの候補（R6＋eq17、R6＋r6m）で、優位性が出ない理由を調べる（2026-11-24、探索期間だけ）。
使い方: python3 studies/09-eq-break-method/pipeline/diag_r6.py > studies/09-eq-break-method/results/diag_r6_2026-11-24.txt
　　　　python3 studies/09-eq-break-method/pipeline/diag_r6.py SPXUSD > studies/09-eq-break-method/results/diag_r6_spx_2026-11-25.txt（銘柄を指定すると A・B だけ）
A. 1h の信号：ブレイク足の終値から +kA と −kA のどちらに先に届くか（24本以内）。R6・v1.7・ランダムな足を比べる。
B. 1h の信号：ブレイク足の終値から h 本後までの、抜けた向きへの値動き（×ATR）の平均。
C. 執行：取引の負け方（SL までの時間、含み益の大きさ）、スプレッドの重さ。
D. 件数：いまの取引のばらつきで、平均 +0.1R を 95% 区間で 0 より上と言うのに要る取引数。"""
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/09-eq-break-method/pipeline"))
from breakout import eqlevel as E  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import atr_series, h1_path, load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

rng = np.random.default_rng(1)
Y2023 = dt.datetime(2023, 1, 1, tzinfo=dt.timezone.utc).timestamp()


def first_touch(H, L, C, b, d, A, k, hz=24):
    up, dn = C[b] + d * k * A, C[b] - d * k * A
    for q in range(b + 1, min(b + 1 + hz, len(C))):
        hi_ = H[q] >= up if d == 1 else L[q] <= up
        lo_ = L[q] <= dn if d == 1 else H[q] >= dn
        if hi_ and lo_:
            return 0
        if hi_:
            return 1
        if lo_:
            return -1
    return 0


def share(v):
    v = np.array(v)
    w, l = (v == 1).sum(), (v == -1).sum()
    p = w / max(w + l, 1)
    return f"{p:.3f} ±{1.96 * np.sqrt(p * (1 - p) / max(w + l, 1)):.3f}（{w + l}件）"


print("# A・B. 1h の信号（探索期間。ブレイク足の終値から）\n")
SYMS = sys.argv[1:] or ["XAUUSD", "EURUSD"]
for sym in SYMS:
    bars = load_bars(h1_path(sym))
    atr = atr_series(bars)
    H, L, C = (np.array([b[k] for b in bars]) for k in "hlc")
    ev = {"R6": RB.detect(bars)[0], "v1.7": E.detect(bars)[0]}
    for per, cond in (("2015〜2022", lambda b: bars[b]["t"] < Y2023), ("2025〜2026", lambda b: bars[b]["t"] >= Y2023)):
        keep = lambda b: split_of(bars, b, 25) == "explore" and cond(b) and atr[b - 1]  # noqa: E731
        idx = [b for b in range(200, len(bars) - 30) if keep(b)]
        rb = rng.choice(idx, min(5000, len(idx)), replace=False)
        rd = rng.choice([1, -1], len(rb))
        print(f"## {sym} {per}")
        for k in (0.5, 1.0, 2.0):
            line = [f"k={k}：ランダム {share([first_touch(H, L, C, b, d, atr[b - 1], k) for b, d in zip(rb, rd)])}"]
            for nm, es in ev.items():
                x = [first_touch(H, L, C, e['b'], 1 if e['dir'] == 'long' else -1, e['atr'], k) for e in es if keep(e['b'])]
                line.append(f"{nm} {share(x)}")
            print("- P(+kA が先)　" + "　".join(line))
        for nm, es in ev.items():
            out = []
            for h in (1, 4, 12, 24):
                v = [(1 if e['dir'] == 'long' else -1) * (C[e['b'] + h] - C[e['b']]) / e['atr'] for e in es if keep(e['b']) and e['b'] + h < len(C)]
                v = np.array(v)
                out.append(f"{h}本後 {v.mean():+.3f}A（±{1.96 * v.std() / np.sqrt(len(v)):.3f}）")
            print(f"- {nm} の抜けた向きへの平均の値動き：" + "、".join(out))
        print()

if sys.argv[1:]:
    sys.exit(0)
print("# C. 執行（探索期間の XAUUSD＋EURUSD の取引）\n")
T = ROOT / "studies/09-eq-break-method/results/trials"
for nm, d in (("R6＋eq17", "exec-r6-eq17"), ("R6＋r6m", "exec-r6-r6m"), ("R6＋eq17＋SL最低幅", "exec-r6-eq17-slmin")):
    rs = [r for r in csv.DictReader(open(T / d / "trades_1m.csv")) if r["skip"] == ""]
    net = np.array([float(r["net"]) for r in rs])
    spr = np.array([float(r["spread_r"]) for r in rs])
    mfe = np.array([float(r["mfe"]) for r in rs])
    hold = np.array([float(r["hold"]) for r in rs])
    rr = np.array([float(r["rr"]) for r in rs])
    sl = np.array([r["res"] == "SL" for r in rs])
    tp = np.array([r["res"] == "TP" for r in rs])
    be = np.array([r["res"] == "BE" for r in rs])
    need = 1 / (1 + np.median(rr))
    print(f"## {nm}（{len(rs)}取引）")
    print(f"- 平均 Net R {net.mean():+.3f}、スプレッドを払う前 {(net + spr).mean():+.3f}（スプレッド／R の平均 {spr.mean():.3f}）")
    print(f"- TP {tp.mean():.1%}・SL {sl.mean():.1%}・建値 {be.mean():.1%}。RR の中央値 {np.median(rr):.2f}（建値なしの損益分岐の勝率 {need:.1%}）")
    print(f"- SL のうち、30分以内 {np.mean(hold[sl] <= 30):.1%}、含み益が 0.3R に届かないまま {np.mean(mfe[sl] < 0.3):.1%}、0.8R（建値に移す前）に届かないまま {np.mean(mfe[sl] < 0.8):.1%}")
    print(f"- 建値で終わった取引の含み益の中央値 {np.median(mfe[be]) if be.any() else float('nan'):.2f}R。全取引で含み益が 1R に届いた割合 {np.mean(mfe >= 1):.1%}、2R {np.mean(mfe >= 2):.1%}")
    sd = net.std(ddof=1)
    n_need = int(np.ceil((1.96 * sd / 0.1) ** 2))
    per_year = len(rs) / 10.0
    print(f"- D. 1取引の Net R の標準偏差 {sd:.2f}。平均が本当に +0.1R でも、95% 区間が 0 を上回るには約 {n_need}取引が要る（いまは年に約 {per_year:.0f}取引）")
    print()
