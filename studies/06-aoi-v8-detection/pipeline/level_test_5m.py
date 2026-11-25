"""level_test.py の「線から ±1ATR」を、5分足で順序を確かめる（OANDA、17銘柄、2026-10-11〜11-06。探索的な記述）。

1h足だけでは、線に届いた足の中で「線に届く前の安値」と「届いた後の安値」を区別できない。level_test.py は届いた足の安値を
数えないので、届いた後に線 − 1ATR まで下げてから上げた場合を +1 と数えてしまう。ここでは、5分足がある期間について、
線に最初に届いた5分足から先を5分足で追い、正しい順序で成果を測る。1h足の近似（br）と並べて、近似の偏りを見る。

使い方: python3 studies/06-aoi-v8-detection/pipeline/level_test_5m.py
出力:   studies/06-aoi-v8-detection/results/level_test_5m/summary.out、tests.csv
"""
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402
import tip_aoi as T  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/level_test_5m"
OUT.mkdir(parents=True, exist_ok=True)
DATA = ROOT / "data/ohlcv-oanda-2026-11"
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def load(path):
    d = json.loads(gzip.open(path).read())
    b = d["bars"] if "bars" in d else d
    return [dict(t=b["t"][i], o=b["o"][i], h=b["h"][i], l=b["l"][i], c=b["c"][i], v=0) for i in range(len(b["t"]))]


def truth(m5t, m5h, m5l, m5c, t0, L, A, d):
    """線 L に最初に届いた5分足から、線 ± 1ATR のどちらに先に届くか（買いの向き。d = −1 は呼ぶ側で反転済み）。"""
    i0, i1 = np.searchsorted(m5t, t0), np.searchsorted(m5t, t0 + 3600)
    k = next((i for i in range(i0, i1) if m5h[i] >= L), None)
    if k is None:
        return None
    end = np.searchsorted(m5t, t0 + 3600 * (LT.HORIZON + 1))
    if m5h[k] >= L + A:
        return 1.0
    for i in range(k + 1, end):
        if m5l[i] <= L - A:
            return -1.0
        if m5h[i] >= L + A:
            return 1.0
    return (m5c[end - 1] - L) / A


def main():
    rng = np.random.default_rng(LT.SEED)
    rnd = random.Random(LT.SEED)
    rows = []
    for p in sorted(DATA.glob("*_1h.json.gz")):
        sym = p.name.split("_")[0]
        bars = load(p)
        m5 = load(DATA / f"{sym}_5m.json.gz")
        t5 = np.array([x["t"] for x in m5])
        split = ["explore"] * len(bars)
        for d, bs in ((1, bars), (-1, T.mirror(bars))):
            h5 = np.array([x["h"] if d == 1 else -x["l"] for x in m5])
            l5 = np.array([x["l"] if d == 1 else -x["h"] for x in m5])
            c5 = np.array([d * x["c"] for x in m5])
            r1 = LT.run_side(bs, d, split, rnd, None)
            near = {r["b"]: r["near"] for r in r1 if r["grp"] == "_near"}
            r1 = [r for r in r1 if r["grp"] != "_near"]
            gaps = [r["gap_m"] for r in r1 if r["grp"] == "AOI"]
            if not gaps:
                continue
            r2 = [r for r in LT.run_side(bs, d, split, rnd, gaps)
                  if all(abs(r["L"] - x) > 2 * LT.P["tip"] * r["atr"] for x in near.get(r["b"], []))]
            for r in r1 + r2:
                if r["t"] < t5[0] or r["t"] + 3600 * (LT.HORIZON + 1) > t5[-1]:
                    continue
                tr = truth(t5, h5, l5, c5, r["t"], r["L"], r["atr"], d)
                if tr is None:
                    continue
                rows.append(dict(sym=sym, grp=r["grp"], d=d, t=r["t"], br_1h=r["br"], br_5m=tr, close_pos=r["close_pos"],
                                 amb=r["amb"], date=sym + pd.Timestamp(r["t"], unit="s").strftime("%Y-%m-%d")))
    D = pd.DataFrame(rows)
    D.to_csv(OUT / "tests.csv", index=False, float_format="%.6g")
    say("# 線から ±1ATR：5分足で順序を確かめる（OANDA 17銘柄、5分足のある 2026-10-11〜11-06、スプレッドなし）")
    say("br_1h＝1h足だけの近似（届いた足の安値を数えない）。br_5m＝線に最初に届いた5分足から先を5分足で追った値。")
    for g, x in D.groupby("grp"):
        lo, hi = LT.boot_ci(x["br_5m"], x["date"], rng)
        lo1, hi1 = LT.boot_ci(x["br_1h"], x["date"], rng)
        loc, hic = LT.boot_ci(x["close_pos"], x["date"], rng)
        say(f"- {g}: {len(x):,}件  br_5m {x.br_5m.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  br_1h {x.br_1h.mean():+.3f}（{lo1:+.3f}〜{hi1:+.3f}）  "
            f"近似と一致 {(np.sign(x.br_5m) == np.sign(x.br_1h)).mean():.1%}  終値の位置 {x.close_pos.mean():+.3f}（{loc:+.3f}〜{hic:+.3f}）")
    a, c = D[D.grp == "AOI"], D[D.grp == "C2 任意の価格"]
    lo, hi = LT.boot_diff(a["br_5m"], a["date"], c["br_5m"], c["date"], rng)
    say(f"- AOI − C2（br_5m）: {a.br_5m.mean() - c.br_5m.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    say("- AOI の銘柄の種類ごと（br_5m）: " + "  ".join(
        f"{nm} {a[a.sym.isin(ss)].br_5m.mean():+.3f}（{a.sym.isin(ss).sum()}）" for nm, ss in
        (("金", ["XAUUSD"]), ("指数", ["JP225USD", "NAS100USD", "SPX500USD", "US30USD"]),
         ("FX・BTC", [s for s in a.sym.unique() if s not in ("XAUUSD", "JP225USD", "NAS100USD", "SPX500USD", "US30USD")]))))
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
