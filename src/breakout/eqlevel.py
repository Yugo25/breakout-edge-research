"""1h の Equal Highs/Lows（EQ 水準）の検出と、その確定ブレイク。手法 v1 の 1h 側（docs/method/1h-eq-break-method.md §3）。

買い（Equal Highs の上抜け）で書き、売りは足を上下反転して同じ処理を通す。A＝ブレイク足の1本前の ATR(14)。b＝ブレイク足。

  山          ：値が左 K 本のどれ以上でもあり、右 K 本（b の前までにある分だけ）のどれ以上でもある足。
                line="wick" は高値の山、"body" は実体の上端 max(始値, 終値) の山、"both" は両方
  水準の候補 L ：b の前 N 本の山の値のうち、(b の1本前の終値 − TOL×A) より上で、(b の終値 − BRK×A) より下のもの
  形成の始まり ：b−1 から過去へたどり、終値が L + TOL×A を超える足（実体で上にいた足）の次の足。そこより前は見ない。
                ヒゲが L を越えただけの足は、形成を切らない（実体で抜けて初めて水準は無効になる）
  タッチ       ：形成の中の山で、値が L ± TOL×A にあるもの
  EQ の条件    ：タッチが2つ以上・最初と最後のタッチが SEP 本以上離れる・となり合うタッチの間に、安値が L − DEP×A 以下の押しが1回以上
  ブレイク     ：b の終値 > L + BRK×A で、形成の中のそれまでの終値はどれも L + BRK×A 以下
  1本で複数    ：タッチの多いもの、同数なら低い（直前の価格に近い）ものを1つ選ぶ
"""
import numpy as np

from .data import atr_series

P_EQ = dict(line="both", k=2, n=160, tol=0.15, sep=3, dep=0.5, brk=0.1)


def mirror(bars):
    return [dict(t=b["t"], o=-b["o"], h=-b["l"], l=-b["h"], c=-b["c"], v=b.get("v", 0)) for b in bars]


def _pivots(x, k):
    """左右 k 本のどれ以上でもある足（右側が k 本そろうもの）。"""
    n = len(x)
    ok = np.zeros(n, bool)
    ok[k:n - k] = True
    for j in range(1, k + 1):
        ok[k:n - k] &= (x[k:n - k] >= x[k - j:n - k - j]) & (x[k:n - k] >= x[k + j:n - k + j])
    return ok


def _events_long(bars, atr, p):
    n = len(bars)
    H = np.array([b["h"] for b in bars])
    Lo = np.array([b["l"] for b in bars])
    C = np.array([b["c"] for b in bars])
    Bt = np.array([max(b["o"], b["c"]) for b in bars])
    k, N = p["k"], p["n"]
    series = {"wick": [H], "body": [Bt], "both": [H, Bt]}[p["line"]]
    pivs = [_pivots(x, k) for x in series]
    out = []
    for b in range(N + k + 15, n):
        a = atr[b - 1]
        if not a or C[b] <= C[b - 1]:
            continue
        tol, lo_v, hi_v = p["tol"] * a, C[b - 1] - p["tol"] * a, C[b] - p["brk"] * a
        if hi_v <= lo_v:
            continue
        w0 = b - N
        cand = []                                   # (位置, 値) の山。右端の k 本は、b の前までの足だけで山かどうかを見る
        for x, pv in zip(series, pivs):
            idx = np.nonzero(pv[w0:b - k])[0] + w0
            for q in range(max(w0, b - k), b):
                if x[q] >= x[q - k:q].max() and (q == b - 1 or x[q] >= x[q + 1:b].max()):
                    idx = np.append(idx, q)
            cand += [(int(q), float(x[q])) for q in idx]
        best = None
        for _, L in sorted(set((0, v) for _, v in cand if lo_v < v < hi_v)):
            over = np.nonzero(C[w0:b] > L + tol)[0]
            start = w0 + int(over[-1]) + 1 if len(over) else w0
            thr = L + p["brk"] * a
            if (C[start:b] > thr).any():
                continue
            tq = sorted(set(q for q, v in cand if q >= start and abs(v - L) <= tol))
            if len(tq) < 2 or tq[-1] - tq[0] < p["sep"]:
                continue
            deep = sum(1 for u, v in zip(tq[:-1], tq[1:]) if v - u >= 2 and Lo[u + 1:v].min() <= L - p["dep"] * a)
            if deep == 0:
                continue
            key = (len(tq), -L)
            if best is None or key > best[0]:
                best = (key, dict(b=b, L=L, atr=a, touches=len(tq), span=b - tq[0], first=tq[0], last=tq[-1], rebounds=deep))
        if best:
            out.append(best[1])
    return out


def detect(bars, p=P_EQ):
    """EQ 水準の確定ブレイクの一覧（時刻順）。各要素：b（ブレイク足）・dir・L（水準）・atr・touches・span（形成本数）。"""
    atr = atr_series(bars, 14)
    out = []
    for d, bs in ((1, bars), (-1, mirror(bars))):
        for e in _events_long(bs, atr, p):
            e["dir"] = "long" if d == 1 else "short"
            e["L"] *= d
            out.append(e)
    out.sort(key=lambda e: (e["b"], e["dir"]))
    return out, atr
