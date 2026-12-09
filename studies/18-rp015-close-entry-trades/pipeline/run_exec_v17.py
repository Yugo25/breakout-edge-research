"""RP-015 追記 v0.3：R6 の確定ブレイク（T）に、手法 v1.7 の1分足のきっかけ（struct="v17"）と v2.1（struct="v21"）を当てる。
計画：studies/18-rp015-close-entry-trades/plan.md の追記 v0.3（成果を計算する前にコミット、211575f）。
RP-009 の run.py（--only-t）と同じ事象・同じ切り出し・同じ設定で、struct だけを替える（RR ≥1.1、TP 上限 3R、tp_mode="next"）。
使い方: python3 studies/18-rp015-close-entry-trades/pipeline/run_exec_v17.py --sym XAUUSD
出力: work/rp015/exec_<sym>_T.csv.gz（1行＝1つのブレイク × 1つの執行）
"""
import argparse
import csv
import gzip
import math
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402
from breakout import exec_ltf as X  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402
from breakout.splits import split_of  # noqa: E402

SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008, "SPXUSD": 0.5}   # 研究 09・RP-009 と同じ
EXECS = {
    "v17": dict(X.P_EXEC, struct="v17", rr_min=1.1, tp_cap=3, tp_mode="next"),
    "v21": dict(X.P_EXEC, struct="v21", rr_min=1.1, tp_cap=3, tp_mode="next"),
}
PRE = 400
WORK = ROOT / "work/rp015"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sym", required=True)
    sym = ap.parse_args().sym
    bars = load_bars(h1_path(sym))
    ev, _ = RB.detect(bars)
    ltf = load_ltf_columns(sym, "1m")
    t = ltf["t"]
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    OR = {d: X.orient(ltf["o"], ltf["h"], ltf["l"], ltf["c"], d) for d in (1, -1)}
    OR1 = {d: X.orient(h1["o"], h1["h"], h1["l"], h1["c"], d) for d in (1, -1)}
    brk = {(e["b"], 1 if e["dir"] == "long" else -1): e for e in ev}
    horizon = math.ceil(24 * 3600 / 3600) + 1
    spread = SPREADS[sym]
    starts = [(b, d) for (b, d) in sorted(brk) if 15 <= b < len(bars) - 1
              and split_of(bars, b, horizon) == "explore" and bars[b]["t"] >= t[0] + 86400 * 5]
    WORK.mkdir(parents=True, exist_ok=True)
    cols = ["sym", "b", "t0", "dir", "exec", "skip", "net", "spread_r", "R", "rr", "res"]
    with gzip.open(WORK / f"exec_{sym}_T.csv.gz", "wt", newline="") as out:
        w = csv.DictWriter(out, fieldnames=cols)
        w.writeheader()
        for b, d in starts:
            O, H, L_, C = OR[d]
            ll = OR1[d][2]
            tb = bars[b]["t"]
            t0 = tb + 3600
            j0 = int(np.searchsorted(t, t0))
            s = max(0, j0 - PRE)
            e_ = min(len(t), int(np.searchsorted(t, t0 + 24 * 3600)) + 2)
            e = brk[(b, d)]
            ein = dict(tb=tb, L=d * e["L"], A=e["atr"], Lb=ll[b], gap=e["gap"])
            if not (ein["A"] > 0):
                continue
            lv = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, b, d, EXECS["v17"])
            for name, p in EXECS.items():
                r = X.simulate(t[s:e_], O[s:e_], H[s:e_], L_[s:e_], C[s:e_], 1, ein, lv, spread, d, p)
                if r is None:
                    continue
                row = dict(sym=sym, b=b, t0=int(t0), dir=d, exec=name, skip=r["skip"])
                if r["skip"] == "":
                    row.update(net=round(r["net"], 5), spread_r=round(r["spread_r"], 5), R=r["R"], rr=round(r["rr"], 4), res=r["res"])
                w.writerow(row)
    print(sym, "ブレイク", len(starts), flush=True)


if __name__ == "__main__":
    main()
