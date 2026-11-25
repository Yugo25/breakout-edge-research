"""level_test.py と同じ検証を、ほかの13銘柄（OANDA 1h、data/ohlcv-1h-oanda）で行う（探索期間のみ、探索的な記述）。

指数4銘柄は 2025-01〜、FX8銘柄・BTC は 2026-01〜、いずれも 2026-10-28 まで。暦の区分は XAUUSD と同じものを使う。

使い方: python3 studies/06-aoi-v8-detection/pipeline/level_test_others.py
出力:   studies/06-aoi-v8-detection/results/level_test_others/summary.out、tests.csv
"""
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402
import tip_aoi as T  # noqa: E402
from breakout.data import load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

OUT = LT.ROOT / "studies/06-aoi-v8-detection/results/level_test_others"
OUT.mkdir(parents=True, exist_ok=True)
INDEX = ["JP225USD", "NAS100USD", "SPX500USD", "US30USD"]
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def main():
    rng = np.random.default_rng(LT.SEED)
    rnd = random.Random(LT.SEED)
    rows = []
    for p in sorted((LT.ROOT / "data/ohlcv-1h-oanda").glob("*.json")):
        if p.stem == "XAUUSD":
            continue
        bars = load_bars(p)
        split = [split_of(bars, i, LT.HORIZON) for i in range(len(bars))]
        for d, bs in ((1, bars), (-1, T.mirror(bars))):
            r1 = LT.run_side(bs, d, split, rnd, None)
            near = {r["b"]: r["near"] for r in r1 if r["grp"] == "_near"}
            r1 = [r for r in r1 if r["grp"] != "_near"]
            gaps = [r["gap_m"] for r in r1 if r["grp"] == "AOI"]
            if not gaps:
                continue
            r2 = [r for r in LT.run_side(bs, d, split, rnd, gaps)
                  if all(abs(r["L"] - x) > 2 * LT.P["tip"] * r["atr"] for x in near.get(r["b"], []))]
            for r in r1 + r2:
                r.pop("near", None)
                rows.append(dict(r, sym=p.stem, date=p.stem + pd.Timestamp(r["t"], unit="s").strftime("%Y-%m-%d")))
    D = pd.DataFrame(rows)
    D.to_csv(OUT / "tests.csv", index=False, float_format="%.6g")
    say("# AOI の線に届いた時点からの検証：ほかの13銘柄（OANDA 1h、探索期間のみ、スプレッドなし）")
    for lab, G in (("13銘柄", D), ("指数4銘柄（2025-01〜）", D[D.sym.isin(INDEX)]), ("FX8銘柄・BTC（2026-01〜）", D[~D.sym.isin(INDEX)])):
        say(f"## {lab}")
        g = {k: x for k, x in G.groupby("grp")}
        for k, x in g.items():
            lo, hi = LT.boot_ci(x["br"], x["date"], rng)
            loc, hic = LT.boot_ci(x["close_pos"], x["date"], rng)
            say(f"- {k}: {len(x):,}件  br {x.br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  終値の位置 {x.close_pos.mean():+.3f}（{loc:+.3f}〜{hic:+.3f}）  "
                f"届いた足の終値から go {x.go.mean():+.3f}")
        a, c = g["AOI"], g["C2 任意の価格"]
        lo, hi = LT.boot_diff(a["br"], a["date"], c["br"], c["date"], rng)
        loc, hic = LT.boot_diff(a["close_pos"], a["date"], c["close_pos"], c["date"], rng)
        say(f"- AOI − C2: br {a.br.mean() - c.br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  終値の位置 {a.close_pos.mean() - c.close_pos.mean():+.3f}（{loc:+.3f}〜{hic:+.3f}）")
    a = D[D.grp == "AOI"]
    say("- 銘柄ごと（AOI の br）: " + "  ".join(f"{s} {x.br.mean():+.2f}（{len(x)}）" for s, x in a.groupby("sym")))
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
