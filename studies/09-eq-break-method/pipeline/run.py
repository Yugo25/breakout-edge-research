"""手法 v1 を大量のデータに通す（探索期間だけ）。仕様は docs/algorithms/eq-break-method-v1.md。

1h の EQ 水準の確定ブレイク（eqlevel）→ 下位足の執行（exec_ltf）。下位足は --tf で選ぶ（1m か 5m）。
1分足があるのは XAUUSD・EURUSD（2025-01〜2026-10）と日経（2026-01〜11）。それより前は5分足だけで、5分足では下位足の構造が粗くなる。
5分足の結果は「パイプラインが最後まで動くことの確認」と「粗い近似」であり、手法の成績ではない。

確認期間・保留期間・前向き期間の成果は計算しない（CLAUDE.md 守ること3）。
使い方: python3 studies/09-eq-break-method/pipeline/run.py [--tf 5m] [--tp next] [--sym JPNIDXJPY]
出力: studies/09-eq-break-method/results/trades_<tf>.csv、summary_<tf>.md、trials.csv（追記）
"""
import os
import argparse
import csv
import datetime as dt
import gzip
import json
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqlevel as E  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from breakout.data import data_src, h1_path, load_bars, load_ltf_columns, resample_htf  # noqa: E402
from breakout.splits import split_of  # noqa: E402

SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008,   # 決定 No.17
           "JPNIDXJPY": 10.0,                     # 仮（本人の記録の 1pip＝10 に合わせた。実際のスプレッドは未確認）
           "SPXUSD": 0.5}                         # 仮（規則書 §2 の SPX500USD と同じ。本人の口座の値は未確認。2026-11-25）
DEFAULT_SYMS = ["XAUUSD", "EURUSD"]
SEED = 20261116
# 4h 足でブレイクを判定するとき（--htf 4h、2026-11-25 の試行）：1h＋1分足の時間を4倍にした値。--set より優先する
H4 = dict(htf_sec=14400, window_min=120, look_min=360, horizon_h=96)
OUT = ROOT / "studies/09-eq-break-method/results"


def load_ltf(sym, tf):
    """下位足。1分足は、2015〜2024 のファイルと 2025年以降のファイルをつなげる（data.load_ltf_columns）。"""
    return load_ltf_columns(sym, tf)


def run_symbol(sym, tf, p, det="v17", htf="1h"):
    """det：1h の検出。v17＝eqlevel（手法 v1.7）、r6＝eqrebound（EQ Break R6 v1.1 の rebound-v6）。
    htf：ブレイクを判定する足。4h なら 1h 足を NY 17:00 から4時間ごとにまとめ、検出は 1h と同じ値（本数）のまま当てる。"""
    bars = load_bars(h1_path(sym))
    if htf == "4h":
        bars = resample_htf(bars, 4)
    hsec = p.get("htf_sec", 3600)
    ev, _ = (RB.detect(bars) if det == "r6" else E.detect(bars))
    ltf = load_ltf(sym, tf)
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    rows = []
    for e in ev:
        if split_of(bars, e["b"], math.ceil(p["horizon_h"] * 3600 / hsec) + 1) != "explore" or bars[e["b"]]["t"] < ltf["t"][0] + 86400 * 5:
            continue
        d = 1 if e["dir"] == "long" else -1
        O, H, L_, C = X.orient(ltf["o"], ltf["h"], ltf["l"], ltf["c"], d)
        o1, hh, ll, cc = X.orient(h1["o"], h1["h"], h1["l"], h1["c"], d)
        lv = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, e["b"], d, p)
        r = X.simulate(ltf["t"], O, H, L_, C, int(tf[:-1]), dict(tb=bars[e["b"]]["t"], L=d * e["L"], A=e["atr"], Lb=ll[e["b"]], gap=e["gap"]),
                       lv, SPREADS[sym], d, dict(p, sl_min_abs=(p.get("sl_min") or {}).get(sym)))
        if r is None:
            continue
        t0 = bars[e["b"]]["t"] + hsec
        rows.append(dict(sym=sym, t0=dt.datetime.fromtimestamp(t0, dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), dir=e["dir"],
                         L=e["L"], touches=e["touches"], span=e["span"], skip=r["skip"],
                         **{k: (round(float(r[k]), 6) if k in r else "") for k in ("wait", "R", "rr", "r_atr", "spread_r", "net", "mfe", "hold")},
                         res=r.get("res", ""), sl_type=r.get("sl_type", ""), tp_type=r.get("tp_type", "")))
    return rows


def boot_ci(x, days, rng, n=2000):
    """日単位のブートストラップ 95% 区間（同じ日の取引はまとめて引く）。"""
    u = sorted(set(days))
    idx = {d: [] for d in u}
    for i, d in enumerate(days):
        idx[d].append(i)
    s = np.array([x[idx[d]].sum() for d in u])
    c = np.array([len(idx[d]) for d in u])
    pick = rng.integers(0, len(u), (n, len(u)))
    m = s[pick].sum(1) / c[pick].sum(1)
    return np.percentile(m, [2.5, 97.5])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tf", default="5m", choices=["1m", "5m"])
    ap.add_argument("--tp", default="nearest", choices=["nearest", "next"])
    ap.add_argument("--sym", nargs="*", default=DEFAULT_SYMS)
    ap.add_argument("--det", default="v17", choices=["v17", "r6"], help="1h の検出（r6＝EQ Break R6 v1.1 の rebound-v6）")
    ap.add_argument("--htf", default="1h", choices=["1h", "4h"], help="ブレイクを判定する足（4h は H4 の値で執行の時間を4倍にする）")
    a = ap.parse_args()
    p = dict(X.P_EXEC, tp_mode=a.tp, **(H4 if a.htf == "4h" else {}))
    rng = np.random.default_rng(SEED)
    rows = []
    for sym in a.sym:
        rows += run_symbol(sym, a.tf, p, a.det, a.htf)
    out_dir = Path(os.environ.get("METHOD_V1_OUT") or OUT)   # 設定を試すとき（trial.py）は別の場所へ。trials.csv はいつも OUT に追記
    out_dir.mkdir(parents=True, exist_ok=True)
    in_trial = bool(os.environ.get("METHOD_V1_OUT"))           # trial.py のフォルダでは、TP の種類をファイル名に付けない（compare_versions がそのまま読める）
    tag = a.tf + ("_h4" if a.htf == "4h" else "") + ("" if a.tp == "nearest" or in_trial else "_" + a.tp) + ("" if a.sym == DEFAULT_SYMS else "_" + "-".join(a.sym))
    with open(out_dir / f"trades_{tag}.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    L = [f"# 手法 v1：探索期間の集計（下位足 {a.tf}、TP＝{a.tp}" + ("、ブレイクの判定＝4h 足" if a.htf == "4h" else "") + ("、1h の検出＝R6 v1.1〔rebound-v6〕" if a.det == "r6" else "") + "）", ""]
    if a.tf != "1m" and a.htf == "1h":
        L += ["**5分足による粗い近似。** 下位足の構造が5分単位になり、1分足の規則とは別物。パイプラインの動作確認として読み、手法の成績とはしない。", ""]
    L += ["期間：探索期間（2015〜2022年、2025-01〜2026-04-27、2026-09-01〜11-15）のうちデータのある範囲。データ："
          + "、".join(f"{s_} {'HistData' if data_src(s_) == 'histdata' else 'Dukascopy（bid）'}" for s_ in a.sym) + "。スプレッド："
          + "、".join(f"{s_} {SPREADS[s_]:g}" for s_ in a.sym) + "（往復1回ぶんを入値に含む）。",
          "区間：日単位ブートストラップ 95%（2,000回、シード固定）。", "",
          "| 銘柄 | 1h の確定ブレイク | 見送り：時間帯 | 窓 | 否定 | 構造なし | タイムアウト | SL近すぎ | RR不足 | 取引 |", "|---|---|---|---|---|---|---|---|---|---|"]
    trial = []
    for sym in a.sym + ["合計"]:
        rs = [r for r in rows if sym == "合計" or r["sym"] == sym]
        c = lambda s: sum(1 for r in rs if r["skip"] == s)  # noqa: E731
        L.append(f"| {sym} | {len(rs)} | {c('時間帯')} | {c('窓')} | {c('否定')} | {c('構造なし')} | {c('タイムアウト')} | {c('SL近すぎ')} | {c('RR不足')} | {c('')} |")
    L += ["", "| 銘柄 | 取引 | TP | SL | BE | 期限 | 平均 Net R（95% 区間） | RR の中央値 | SL 幅の中央値（×ATR） |", "|---|---|---|---|---|---|---|---|---|"]
    for sym in a.sym + ["合計"]:
        tr = [r for r in rows if r["skip"] == "" and (sym == "合計" or r["sym"] == sym)]
        if len(tr) < 5:
            L.append(f"| {sym} | {len(tr)} | | | | | （件数不足） | | |")
            continue
        net = np.array([r["net"] for r in tr])
        lo, hi = boot_ci(net, [r["sym"] + r["t0"][:10] for r in tr], rng)
        k = lambda s: sum(1 for r in tr if r["res"] == s)  # noqa: E731
        L.append(f"| {sym} | {len(tr)} | {k('TP')} | {k('SL')} | {k('BE')} | {k('期限')} | {net.mean():+.3f}R（{lo:+.3f}〜{hi:+.3f}） | "
                 f"{np.median([r['rr'] for r in tr]):.2f} | {np.median([r['r_atr'] for r in tr]):.2f} |")
        trial.append((sym, len(tr), net.mean(), lo, hi))
    (out_dir / f"summary_{tag}.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))

    tpath = OUT / "trials.csv"
    new = not tpath.exists()
    with open(tpath, "a", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "split", "ltf", "eq_params", "exec_params", "sym", "n", "net", "lo", "hi"])
        for sym, n, m, lo, hi in trial:
            w.writerow([dt.date.today().isoformat(), "explore", a.tf + ("+4h" if a.htf == "4h" else ""), json.dumps(dict(RB.P_REB6, detector="r6") if a.det == "r6" else E.P_EQ, sort_keys=True),
                        json.dumps({k: v for k, v in p.items()}, sort_keys=True), sym, n, f"{m:.4f}", f"{lo:.4f}", f"{hi:.4f}"])


if __name__ == "__main__":
    main()
