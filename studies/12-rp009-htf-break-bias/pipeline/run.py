"""RP-009：1h の EQ（R6）の確定ブレイクの直後（T）と、ブレイクのない 1h 足の確定（C）とで、同じ1分足の執行を当てて比べる。
計画：studies/12-rp009-htf-break-bias/plan.md（結果を見る前にコミット、91f00d6）。

T：eqrebound.detect の確定ブレイク（研究 09 の exec-r6-eq17・exec-r6-r6m・spx-r6-* と同じ事象と設定）。
C：探索期間のすべての 1h 足 × 買い・売り。その足・その向きで R6 の確定ブレイクが起きたものを除く。
執行は exec_ltf.simulate をそのまま使う。速さのため、1分足を事象のまわり（確定の 400本前〜24時間後）で切り出して渡す。
simulate が見るのは確定の 200本前（r6m）・185本前（eq17）・90分前（構造）までなので、結果は変わらない（T で研究 09 と一致を確かめる）。

確認期間・保留期間・前向き期間の成果は計算しない（split_of が "explore" の事象だけ）。
使い方: python3 studies/12-rp009-htf-break-bias/pipeline/run.py --sym XAUUSD [--limit N]
出力: work/rp009/events_<sym>.csv.gz（1行＝1つの起点 × 1つの執行）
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

SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008, "SPXUSD": 0.5}   # 研究 09 と同じ
EXECS = {
    "eq17": dict(X.P_EXEC, struct="eq17", rr_min=1.1, tp_cap=3, tp_mode="next"),
    "r6m": dict(X.P_EXEC, struct="r6m", rr_min=1.1, tp_cap=3, tp_mode="next"),
}
PRE = 400            # 確定の何本前から1分足を切り出すか
AFTER_PREV = 6       # C1：手前この本数以内に同じ向きのブレイクがあれば印をつける
WORK = ROOT / "work/rp009"


def y_dir(H, L_, C, t, j, R, horizon_s=24 * 3600):
    """入値（1分足 j の終値、スプレッド無し）から +1R と −1R のどちらに先に届くか。向きはそろえた系列。
    1＝+1R が先、0＝−1R が先、0.5＝同じ足で両方、nan＝24時間以内にどちらにも届かない。"""
    end = int(np.searchsorted(t, t[j] + horizon_s, side="right"))
    if end <= j + 1:
        return float("nan")
    up = np.nonzero(H[j + 1:end] >= C[j] + R)[0]
    dn = np.nonzero(L_[j + 1:end] <= C[j] - R)[0]
    iu = up[0] if len(up) else np.inf
    idn = dn[0] if len(dn) else np.inf
    if iu == np.inf and idn == np.inf:
        return float("nan")
    if iu == idn:
        return 0.5
    return 1.0 if iu < idn else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sym", required=True)
    ap.add_argument("--limit", type=int, default=0, help="動作確認用：起点の数を絞る（T は全部）")
    ap.add_argument("--only-t", action="store_true", help="T だけ（研究 09 との一致の確認）")
    a = ap.parse_args()
    sym = a.sym
    bars = load_bars(h1_path(sym))
    ev, A1 = RB.detect(bars)
    ltf = load_ltf_columns(sym, "1m")
    t = ltf["t"]
    h1 = {k: np.array([b[k] for b in bars], float) for k in "ohlc"}
    OR = {d: X.orient(ltf["o"], ltf["h"], ltf["l"], ltf["c"], d) for d in (1, -1)}
    OR1 = {d: X.orient(h1["o"], h1["h"], h1["l"], h1["c"], d) for d in (1, -1)}
    brk = {(e["b"], 1 if e["dir"] == "long" else -1): e for e in ev}
    horizon = math.ceil(24 * 3600 / 3600) + 1          # 研究 09 の run.py と同じ（horizon_h＝24 → 25本）
    spread = SPREADS[sym]

    starts = []
    for b in range(15, len(bars) - 1):
        if split_of(bars, b, horizon) != "explore" or bars[b]["t"] < t[0] + 86400 * 5:
            continue
        for d in (1, -1):
            if (b, d) in brk:
                starts.append((b, d, "T"))
            elif not a.only_t:
                starts.append((b, d, "C"))
    if a.limit:
        rng = np.random.default_rng(20261204)
        cs = [s for s in starts if s[2] == "C"]
        keep = set(map(tuple, (cs[i] for i in rng.choice(len(cs), min(a.limit, len(cs)), replace=False))))
        starts = [s for s in starts if s[2] == "T" or s in keep]
    print(sym, "起点", len(starts), "（T", sum(s[2] == "T" for s in starts), "）", flush=True)

    WORK.mkdir(parents=True, exist_ok=True)
    out = gzip.open(WORK / f"events_{sym}{'_T' if a.only_t else ''}{'_lim' if a.limit else ''}.csv.gz", "wt", newline="")
    cols = ["sym", "cond", "b", "t0", "dir", "exec", "skip", "net", "spread_r", "R", "rr", "res", "ydir", "x_body", "prev_up",
            "recent_brk", "gap"]
    w = csv.DictWriter(out, fieldnames=cols)
    w.writeheader()
    for n, (b, d, cond) in enumerate(starts):
        O, H, L_, C = OR[d]
        o1, hh, ll, cc = OR1[d]
        tb = bars[b]["t"]
        t0 = tb + 3600
        j0 = int(np.searchsorted(t, t0))
        s = max(0, j0 - PRE)
        e_ = min(len(t), int(np.searchsorted(t, t0 + 24 * 3600)) + 2)
        ts, Os, Hs, Ls, Cs = t[s:e_], O[s:e_], H[s:e_], L_[s:e_], C[s:e_]
        if cond == "T":
            e = brk[(b, d)]
            ein = dict(tb=tb, L=d * e["L"], A=e["atr"], Lb=ll[b], gap=e["gap"])
        else:
            ein = dict(tb=tb, L=min(o1[b], cc[b]), A=float(A1[b - 1]), Lb=ll[b], gap=False)
        if not (ein["A"] > 0):
            continue
        lv = X.tp_levels(h1["o"], h1["h"], h1["l"], h1["c"], ev, b, d, EXECS["eq17"])   # TP の候補は執行の struct に依らない
        x_body = (cc[b] - o1[b]) / ein["A"]
        prev_up = int(cc[b] > cc[b - 1])
        recent = int(any((q, d) in brk for q in range(b - AFTER_PREV, b)))
        for name, p in EXECS.items():
            r = X.simulate(ts, Os, Hs, Ls, Cs, 1, ein, lv, spread, d, p)
            if r is None:
                continue
            row = dict(sym=sym, cond=cond, b=b, t0=int(t0), dir=d, exec=name, skip=r["skip"], x_body=round(x_body, 4),
                       prev_up=prev_up, recent_brk=recent, gap=int(bool(ein["gap"])))
            if r["skip"] == "":
                row.update(net=round(r["net"], 5), spread_r=round(r["spread_r"], 5), R=r["R"], rr=round(r["rr"], 4), res=r["res"],
                           ydir=y_dir(Hs, Ls, Cs, ts, r["j"], r["R"]))
            w.writerow(row)
        if n % 5000 == 0:
            print(sym, n, flush=True)
    out.close()


if __name__ == "__main__":
    main()
