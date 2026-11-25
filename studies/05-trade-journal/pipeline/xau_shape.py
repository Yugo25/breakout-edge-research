"""大きな標本での確認：XAUUSD（Dukascopy、探索期間）の第7版の事象で、ブレイク足の大きさと進行方向の髭が
+1R（SL はブレイク足の外、24本）に届く割合と関係するかを調べる（探索的）。

使い方: python3 studies/05-trade-journal/pipeline/xau_shape.py   （先に studies/04-rp004-break-quality/pipeline/stage0_detect.py）
出力:   studies/05-trade-journal/results/xau_shape.out、xau_shape.csv

区切り（髭25%・1ATR・実体60%）は、実トレードの分析（journal_trades.py）と同じ丸い値。
差の信頼区間は、日付ごとのブロックで2000回のブートストラップ（シード固定）。
"""
import json
import math

import numpy as np
from common import RESULTS, ROOT, shape

from breakout.data import load_bars
from breakout.outcomes import hit_kr

SPREAD, B, SEED = 0.35, 2000, 20261108
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    bars = load_bars()
    events = json.loads((ROOT / "work/rp004/aoi_events.json").read_text())["events"]
    rows = []
    for e in events:
        if e["split"] != "explore":
            continue
        b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
        s = shape(bars[b], d, A)
        h = hit_kr(bars, b, d, A, SPREAD, 1.0, horizon=24)
        if s is None or h is None:
            continue
        rows.append(dict(date=e["time_utc"][:10], chain=e["chain"], hit=h["hit"], net=h["net"], **s))
    import pandas as pd
    pd.DataFrame(rows).to_csv(RESULTS / "xau_shape.csv", index=False, float_format="%.4g")
    rng = np.random.default_rng(SEED)
    dates = sorted({r["date"] for r in rows})
    by_date = {dt: [i for i, r in enumerate(rows) if r["date"] == dt] for dt in dates}
    say(f"XAUUSD 第7版・探索期間 {len(rows)}件（{dates[0]}〜{dates[-1]}）、+1R の到達（スプレッド0.35ドル込み、24本）")
    base = sum(r["hit"] for r in rows) / len(rows)
    say(f"全体: {sum(r['hit'] for r in rows)}/{len(rows)} = {base:.1%}、平均損益 {np.mean([r['net'] for r in rows]):+.3f}R")

    def cmp(label, f):
        a = [i for i, r in enumerate(rows) if f(r)]
        b = [i for i, r in enumerate(rows) if not f(r)]
        ka, kb = sum(rows[i]["hit"] for i in a), sum(rows[i]["hit"] for i in b)
        diffs = []
        for _ in range(B):
            idx = np.concatenate([by_date[dates[j]] for j in rng.integers(0, len(dates), len(dates))])
            fa = [rows[i]["hit"] for i in idx if f(rows[i])]
            fb = [rows[i]["hit"] for i in idx if not f(rows[i])]
            if fa and fb:
                diffs.append(np.mean(fa) - np.mean(fb))
        lo, hi = np.percentile(diffs, [2.5, 97.5])
        la, ha = wilson(ka, len(a))
        lb, hb = wilson(kb, len(b))
        na = np.mean([rows[i]["net"] for i in a])
        nb = np.mean([rows[i]["net"] for i in b])
        say(f"{label}: 該当 {ka}/{len(a)} = {ka / len(a):.1%}（{la:.1%}〜{ha:.1%}）平均 {na:+.3f}R | "
            f"非該当 {kb}/{len(b)} = {kb / len(b):.1%}（{lb:.1%}〜{hb:.1%}）平均 {nb:+.3f}R | "
            f"差 {ka / len(a) - kb / len(b):+.1%}（{lo:+.1%}〜{hi:+.1%}）")

    cmp("進行方向の髭 >= 25%", lambda r: r["wick_dir"] >= 0.25)
    cmp("大きさ >= 1ATR", lambda r: r["size_atr"] >= 1.0)
    cmp("実体 >= 60%", lambda r: r["body_ratio"] >= 0.6)
    cmp("1ATR以上かつ髭25%未満", lambda r: r["size_atr"] >= 1.0 and r["wick_dir"] < 0.25)
    say("\n進行方向の髭の割合で5つに分けた +1R の到達率:")
    qs = np.quantile([r["wick_dir"] for r in rows], [0, .2, .4, .6, .8, 1])
    for lo, hi in zip(qs[:-1], qs[1:]):
        g = [r for r in rows if lo <= r["wick_dir"] <= hi]
        k = sum(r["hit"] for r in g)
        say(f"  髭 {lo:.2f}〜{hi:.2f}: {k}/{len(g)} = {k / len(g):.1%}")
    say("大きさ（ATR）で5つに分けた +1R の到達率:")
    qs = np.quantile([r["size_atr"] for r in rows], [0, .2, .4, .6, .8, 1])
    for lo, hi in zip(qs[:-1], qs[1:]):
        g = [r for r in rows if lo <= r["size_atr"] <= hi]
        k = sum(r["hit"] for r in g)
        say(f"  大きさ {lo:.2f}〜{hi:.2f}: {k}/{len(g)} = {k / len(g):.1%}")
    (RESULTS / "xau_shape.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
