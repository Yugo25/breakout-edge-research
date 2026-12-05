"""RP-010 の頑健性の確認（計画にない、結果を見たあとの確認。判定には使わない）。

T の Y1 が欠ける割合（4.8%）が対照（2.8%）より高かったので、欠けた事象の扱いで結論が変わらないかを見る。
  R1：同じ 1h 足で +1A と −1A の両方に届いた事象を、1分足でどちらが先かを決める（同じ1分足なら 0.5）
  R2：同じ足で両方 → 0.5 とする（1分足を使わない）
  R3：24本以内にどちらにも届かない事象を 0.5 として加える（R1 に加えて）
あわせて、スプレッドのおおよその重さ（スプレッド ÷ A の中央値）を出す。
出力：studies/13-rp010-1h-break-bias/results/robust.md
"""
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import boot_diff, fmt, load  # noqa: E402
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402

HZ = 24
SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008, "SPXUSD": 0.5}   # 研究 09 と同じ


def resolve(sym, rows):
    """y1 が欠けた (b, dir) について、(種類, 1分足で決めた値) を返す。種類：tie（同じ足で両方）・none（届かない）。"""
    bars = load_bars(h1_path(sym))
    t = np.array([b["t"] for b in bars], float)
    O, H, L, C = (np.array([b[k] for b in bars], float) for k in "ohlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]
    m = load_ltf_columns(sym, "1m")
    out = {}
    for b, d in rows:
        up, dn = C[b] + d * A[b], C[b] - d * A[b]
        kind, val = "none", np.nan
        for q in range(b + 1, b + 1 + HZ):
            u = H[q] >= up if d == 1 else L[q] <= up
            w = L[q] <= dn if d == 1 else H[q] >= dn
            if u and w:
                kind = "tie"
                i0, i1 = np.searchsorted(m["t"], t[q]), np.searchsorted(m["t"], t[q] + 3600)
                hh, ll = m["h"][i0:i1], m["l"][i0:i1]
                uu = (hh >= up) if d == 1 else (ll <= up)
                ww = (ll <= dn) if d == 1 else (hh >= dn)
                fu = np.argmax(uu) if uu.any() else 10**9
                fw = np.argmax(ww) if ww.any() else 10**9
                val = 0.5 if fu == fw else (1.0 if fu < fw else 0.0)
                break
            if u or w:
                raise RuntimeError("y1 があるはずの事象")
        out[(b, d)] = (kind, val)
    return out


def main():
    d = load()
    d["kind"] = np.where(d.y1.isna(), "", "ok")
    d["y1_r1"] = d["y1"]
    for sym in d.sym.unique():
        miss = d[(d.sym == sym) & d.y1.isna()]
        res = resolve(sym, list(zip(miss.b, miss.dir)))
        idx = miss.index
        d.loc[idx, "kind"] = [res[(b, k)][0] for b, k in zip(miss.b, miss.dir)]
        d.loc[idx, "y1_r1"] = [res[(b, k)][1] for b, k in zip(miss.b, miss.dir)]
    d["y1_r2"] = np.where(d.kind == "tie", 0.5, d.y1)
    d["y1_r3"] = np.where(d.kind == "none", 0.5, d.y1_r1)
    rng = np.random.default_rng(20261205)
    T, N = d[d.r6 == 1], d[d.r6 == 0]
    cuts = np.percentile(T["x_body"], [20, 40, 60, 80])
    L = ["# RP-010 の頑健性の確認（結果を見たあとの確認。判定には使わない）", "",
         "| | T | C0 |", "|---|---|---|"]
    for k, lab in (("tie", "同じ 1h 足で ±1A の両方"), ("none", "24本以内に届かない")):
        L.append(f"| {lab} | {100 * (T.kind == k).mean():.1f}% | {100 * (N.kind == k).mean():.1f}% |")
    L += ["", "| 扱い | 対照 | T | 対照 | 差 | 95% 区間 |", "|---|---|---|---|---|---|"]
    for y, lab in (("y1", "計画どおり（両方・届かないは除く）"), ("y1_r1", "R1 両方を1分足で決める"), ("y1_r2", "R2 両方を 0.5"),
                   ("y1_r3", "R3 R1＋届かないを 0.5")):
        for cn, C, cu in (("C0", N, None), ("C2", N[N.prev_up == 1], cuts)):
            L.append(f"| {lab} | {cn} | {fmt(boot_diff(T, C, y, rng, cu), y)} |")
    L += ["", "スプレッドの重さ（T の事象、スプレッド ÷ A の中央値。±1A で取引したときの1回ぶんのコストのおおよそ）：", "",
          "| 銘柄 | 2015〜2022 | 2025〜2026 |", "|---|---|---|"]
    for sym in ("XAUUSD", "EURUSD", "SPXUSD"):
        bars = load_bars(h1_path(sym))
        H, L_, C = (np.array([b[k] for b in bars], float) for k in "hlc")
        A = np.full(len(C), np.nan)
        A[1:] = RB._atr(H, L_, C)[:-1]
        g = T[T.sym == sym]
        v = SPREADS[sym] / A[g.b.values]
        L.append(f"| {sym} | {np.median(v[g.era.values == '2015〜2022']):.3f} | {np.median(v[g.era.values == '2025〜2026']):.3f} |")
    out = ROOT / "studies/13-rp010-1h-break-bias/results/robust.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
