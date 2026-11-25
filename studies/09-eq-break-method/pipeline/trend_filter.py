"""1h＋1分足の取引に、トレンドのフィルターをかけたらどうなるか（2026-11-25、探索期間だけ。事後の絞り込み）。

本人の案：「1h と 1m の今の手法に、トレンドのフィルターをつけたらどうだろう」。
フィルターは、結果を見る前に次の3つに決めた（どれも、ブレイク足の確定の時点で分かる値だけを使う）：
  T1 20日の流れ：ブレイク足の終値 − 480本前（約20日）の終値 の符号が、ブレイクの向きと同じ（RP-007 の F1 と同じ定義）
  T2 1h の EMA200：ブレイク足の終値が 1h の EMA(200) より、ブレイクの向きの側にある（買いなら上）
  T3 日足の SMA50：前日（NY 17:00 で区切った日足）の終値が、その日までの日足 SMA(50) より、ブレイクの向きの側にある
取引は、既存の試行（trials/ の trades）をそのまま使い、フィルターに合う取引（順張り）と合わない取引（逆張り）に分ける。
区間：日単位ブートストラップ 2,000回（シード 20261125）。差（順張り − 逆張り）も同じ日の取引をまとめて引く。
使い方: python3 studies/09-eq-break-method/pipeline/trend_filter.py [--record] > studies/09-eq-break-method/results/trend_filter_2026-11-25.txt
（--record：順張りに絞った各組み合わせを studies/09-eq-break-method/results/trials.csv に追記する）
"""
import csv
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import h1_path, load_bars, resample_htf  # noqa: E402

T = ROOT / "studies/09-eq-break-method/results/trials"
SETS = [("R6＋eq17", "exec-r6-eq17/trades_1m.csv", ["XAUUSD", "EURUSD"]),
        ("R6＋eq17", "spx-r6-eq17/trades_1m_SPXUSD.csv", ["SPXUSD"]),
        ("v1.7＋eq17", "exec-eq17/trades_1m.csv", ["XAUUSD", "EURUSD"]),
        ("v1.7＋eq17", "spx-v17-eq17/trades_1m_SPXUSD.csv", ["SPXUSD"])]
FILTERS = ("T1 20日の流れ", "T2 1h EMA200", "T3 日足 SMA50")


def ema(x, n):
    out = np.empty_like(x)
    a = 2 / (n + 1)
    out[0] = x[0]
    for i in range(1, len(x)):
        out[i] = a * x[i] + (1 - a) * out[i - 1]
    return out


def trend_table(sym):
    """1h の足の時刻 → (T1, T2, T3) の向き（+1 上・−1 下・0 不明）。"""
    bars = load_bars(h1_path(sym))
    C = np.array([b["c"] for b in bars])
    t = np.array([b["t"] for b in bars])
    e200 = ema(C, 200)
    days = resample_htf(bars, 24)
    dt_ = np.array([d["t"] for d in days])
    dc = np.array([d["c"] for d in days])
    sma = np.array([dc[max(0, i - 49):i + 1].mean() if i >= 49 else np.nan for i in range(len(dc))])
    out = {}
    for i in range(len(bars)):
        t1 = np.sign(C[i] - C[i - 480]) if i >= 480 else 0
        t2 = np.sign(C[i] - e200[i]) if i >= 400 else 0
        k = np.searchsorted(dt_, t[i], side="right") - 2      # いまの日の1つ前の日（もう閉じている日）
        t3 = np.sign(dc[k] - sma[k]) if k >= 49 and not np.isnan(sma[k]) else 0
        out[int(t[i])] = (t1, t2, t3)
    return out


def boot(x, days, rng, B=2000):
    u = sorted(set(days))
    ix = {d: i for i, d in enumerate(u)}
    s = np.zeros(len(u))
    c = np.zeros(len(u))
    for v, d in zip(x, days):
        s[ix[d]] += v
        c[ix[d]] += 1
    p = rng.integers(0, len(u), (B, len(u)))
    return np.percentile(s[p].sum(1) / np.maximum(c[p].sum(1), 1), [2.5, 97.5])


def diff_boot(xa, da, xb, db, rng, B=2000):
    u = sorted(set(da) | set(db))
    ix = {d: i for i, d in enumerate(u)}
    sa, ca, sb, cb = (np.zeros(len(u)) for _ in range(4))
    for v, d in zip(xa, da):
        sa[ix[d]] += v
        ca[ix[d]] += 1
    for v, d in zip(xb, db):
        sb[ix[d]] += v
        cb[ix[d]] += 1
    p = rng.integers(0, len(u), (B, len(u)))
    m = sa[p].sum(1) / np.maximum(ca[p].sum(1), 1) - sb[p].sum(1) / np.maximum(cb[p].sum(1), 1)
    return np.percentile(m, [2.5, 97.5])


def main():
    rng = np.random.default_rng(20261125)
    record = "--record" in sys.argv
    trial_rows = []
    tabs = {}
    print("# トレンドのフィルター（1h＋1分足、探索期間）\n")
    for nm, f, syms in SETS:
        rows = [r for r in csv.DictReader(open(T / f)) if r["skip"] == "" and r["sym"] in syms]
        for sym in syms:
            if sym not in tabs:
                tabs[sym] = trend_table(sym)
            rs = [r for r in rows if r["sym"] == sym]
            print(f"## {nm}　{sym}（{len(rs)}取引）\n")
            print("| フィルター | 順張り：取引 | Net R（95% 区間） | 払う前 | 逆張り：取引 | Net R | 差（順−逆、95% 区間） | 順張り 2015〜2022 | 順張り 2025〜2026 |")
            print("|---|---|---|---|---|---|---|---|---|")
            for fi, fname in enumerate(FILTERS):
                al, co = [], []
                for r in rs:
                    tb = int(dt.datetime.strptime(r["t0"], "%Y-%m-%d %H:%M").replace(tzinfo=dt.timezone.utc).timestamp()) - 3600
                    tr = tabs[sym].get(tb, (0, 0, 0))[fi]
                    d = 1 if r["dir"] == "long" else -1
                    if tr == 0:
                        continue
                    (al if tr == d else co).append(r)
                g = lambda L: np.array([float(r["net"]) for r in L])                       # noqa: E731
                gr = lambda L: np.array([float(r["net"]) + float(r["spread_r"]) for r in L])  # noqa: E731
                dy = lambda L: [r["t0"][:10] for r in L]                                     # noqa: E731
                a_lo, a_hi = boot(g(al), dy(al), rng)
                c_lo, c_hi = boot(g(co), dy(co), rng)
                d_lo, d_hi = diff_boot(g(al), dy(al), g(co), dy(co), rng)
                p1 = [r for r in al if r["t0"] < "2023"]
                p2 = [r for r in al if r["t0"] >= "2025"]
                print(f"| {fname} | {len(al)} | {g(al).mean():+.3f}R（{a_lo:+.3f}〜{a_hi:+.3f}） | {gr(al).mean():+.3f}R | {len(co)} | "
                      f"{g(co).mean():+.3f}R（{c_lo:+.3f}〜{c_hi:+.3f}） | {g(al).mean() - g(co).mean():+.3f}R（{d_lo:+.3f}〜{d_hi:+.3f}） | "
                      f"{len(p1)}・{g(p1).mean():+.3f}R | {len(p2)}・{g(p2).mean():+.3f}R |")
                trial_rows.append([dt.date.today().isoformat(), "explore", "1m", json.dumps({"detector": nm}, ensure_ascii=False),
                                   json.dumps({"base": f.split("/")[0], "trend_filter": fname, "side": "順張りだけ"}, ensure_ascii=False),
                                   sym, len(al), f"{g(al).mean():.4f}", f"{a_lo:.4f}", f"{a_hi:.4f}"])
            print()
    if record:
        with open(ROOT / "studies/09-eq-break-method/results/trials.csv", "a", newline="") as fo:
            csv.writer(fo).writerows(trial_rows)


if __name__ == "__main__":
    main()
