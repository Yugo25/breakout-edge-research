"""RP-012：1h の EQ（R6）の線を越えた事象を、結末（刈り取り・定着）で分ける。成果は使わない（足 q までの値だけで決まる）。
計画：studies/15-rp012-sweep-reversal/plan.md。

線：eqrebound.active_lines（足 p−1 までの値で成り立っている R6 の EQ の線）。Equal High（"long" の線）で書き、Equal Low は上下を反転。
  越え（足 p）：高値が 線＋m·A を超えた最初の足（A＝足 p の1本前の ATR(14)）。線ごとに最初の1回だけ（向き・線の値で同じ線とみなす）。
  結末（足 p〜p+W）：
    刈り（wick）：足 p の終値が線以下（ヒゲで越えて、内側で閉じた）→ q＝p
    刈り（fail）：足 p の終値は線より上。p+1〜p+W に終値が線以下に戻った最初の足 → q
    定着（accept）：p〜p+W の終値がすべて線より上 → q＝p+W（続きの向きの事象）
  刈りの事象（S）は、足 q の確定で逆向き（Equal High なら売り）。同じ足 q・同じ向きの事象は1つにまとめる（線の数を n_lines に）。
  r6brk：足 p が R6 の確定ブレイク（detect）でもある。
対照 Cs（ふつうの高値）：線の代わりに「手前20本の最高値」（Equal Low なら最安値）で同じ定義。同じ足 q・同じ向きに EQ の事象があるものは除く。
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402

M_PEN = 0.05      # 越えの最小幅 ×A
W = 3             # 戻りを待つ本数（p の後）
LOOK = 20         # 対照の「ふつうの高値」の本数


def _outcome(Cd, Ld, p, n):
    """向きをそろえた終値 Cd（線の外が正）で、足 p からの結末。返り値 (種類, q)。"""
    if Cd[p] <= Ld:
        return "wick", p
    for q in range(p + 1, min(p + W, n - 1) + 1):
        if Cd[q] <= Ld:
            return "fail", q
    return "accept", min(p + W, n - 1)


def eq_events(bars):
    t = np.array([x["t"] for x in bars], float)
    H, L, C = (np.array([x[k] for x in bars], float) for k in "hlc")
    n = len(C)
    al = RB.active_lines(bars)
    brk, _ = RB.detect(bars)
    sbrk = {(e["b"], e["dir"], round(e["L"], 8)) for e in brk}
    seen, rows = set(), []
    for x in al:
        key = (x["dir"], round(x["L"], 8))
        if key in seen:
            continue
        b, s = x["b"], 1 if x["dir"] == "long" else -1
        Hd = H[b] if s == 1 else -L[b]
        if not (x["atr"] > 0 and Hd > s * x["L"] + M_PEN * x["atr"]):
            continue
        seen.add(key)
        Cd = s * C
        kind, q = _outcome(Cd, s * x["L"], b, n)
        hi = (H[b:q + 1].max() if s == 1 else -L[b:q + 1].min())
        # これまで線を（m·A 以下で）突いた足の数：2つ目のスイングの後〜p−1
        pre = H[x["s2"] + 1:b] if s == 1 else -L[x["s2"] + 1:b]
        rows.append(dict(p=b, q=q, side=s, kind=kind, L=x["L"], A=x["atr"], s1=x["s1"], s2=x["s2"],
                         depth=round((hi - s * x["L"]) / x["atr"], 4),
                         back=round((s * x["L"] - Cd[q]) / x["atr"], 4),
                         pokes=int((pre > s * x["L"]).sum()), span=b - x["s1"],
                         r6brk=int((b, x["dir"], round(x["L"], 8)) in sbrk)))
    ev = pd.DataFrame(rows)
    ev["t_p"] = t[ev.p.values].astype(int)
    ev["t_q"] = t[ev.q.values].astype(int)
    return ev


def swing_events(bars):
    """対照 Cs：手前20本の最高値（最安値）を越えた足 p。線は足 p−1 までの値。"""
    t = np.array([x["t"] for x in bars], float)
    H, L, C = (np.array([x[k] for x in bars], float) for k in "hlc")
    A = np.full(len(C), np.nan)
    A[1:] = RB._atr(H, L, C)[:-1]
    n = len(C)
    hi20 = pd.Series(H).shift(1).rolling(LOOK).max().values
    lo20 = pd.Series(L).shift(1).rolling(LOOK).min().values
    rows = []
    for s, lvl in ((1, hi20), (-1, -lo20)):
        Hd, Cd = (H, C) if s == 1 else (-L, -C)
        pen = np.nonzero((A > 0) & (Hd > lvl + M_PEN * A))[0]
        for b in pen:
            kind, q = _outcome(Cd, lvl[b], b, n)
            hi = Hd[b:q + 1].max()
            rows.append(dict(p=b, q=q, side=s, kind=kind, L=s * lvl[b], A=A[b],
                             depth=round((hi - lvl[b]) / A[b], 4), back=round((lvl[b] - Cd[q]) / A[b], 4)))
    ev = pd.DataFrame(rows)
    ev["t_p"] = t[ev.p.values].astype(int)
    ev["t_q"] = t[ev.q.values].astype(int)
    return ev
