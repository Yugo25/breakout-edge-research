"""Lower-timeframe execution for method v1 (docs/algorithms/eq-break-method-v1.md §4-§7).

After a confirmed 1-hour EQ-level break (eqlevel.detect), enter on the lower-timeframe bar
(normally 1-minute) that closes above a lower-timeframe equal high; place the stop beyond the
latest pullback low (or beyond the level if that is too close) and the target just before the
nearest 1-hour level (pivots and earlier EQ levels). Written for longs; shorts flip the bars
(orient). Durations are held in minutes and converted to bars with `bar_min`, so the same
functions run on 1-minute or 5-minute bars. A = 1-hour ATR(14) one bar before the break,
L = EQ level, t0 = time the break bar closes.

Output labels are kept in Japanese because stored results and pipelines use them:
  skip     : "窓" gap at the break bar, "時間帯" blocked hours, "否定" break negated,
             "急変" sudden spike, "SL近すぎ" stop too close, "RR不足" reward/risk too low,
             "タイムアウト" no trigger in the window, "構造なし" no structure found, "" = traded
  sl_type  : "起点" structure origin, "水準の外" beyond the 1h level, "最低幅" widened to the minimum
  tp_type  : "既定" default multiple, "既定（水準が遠い）" default (level too far), "直近" nearest level,
             "直近（EQ の線）" nearest EQ line, "先" a farther level, "上限" capped
  res      : "TP", "SL", "BE" breakeven, "期限" time expiry
"""
from __future__ import annotations

import datetime as dt
import math
from zoneinfo import ZoneInfo

from typing import Any

import numpy as np

NY = ZoneInfo("America/New_York")

P_EXEC: dict[str, Any] = dict(
    window_min=30,      # minutes to wait for the trigger after the 1h close
    look_min=90,        # look for structure from this many minutes before the 1h close
    form_min=30,        # a structure level must have stood this many minutes since price last closed above it (or since the window start). 15 -> 30 in v1.5 (trader's decision)
    skip_gap=True,      # skip if the 1h break bar gapped over the level
    sw_min=2,           # lower-timeframe trough: minutes on each side (sl_origin="leg" only; structure levels need not be pivots)
    sep_min=3,          # min minutes between first and last touch (and the two matching highs). 2 -> 3 in v1.6 (trader's decision)
    eq_depth=0.15,      # min pullback depth inside the equal highs x A
    eq_tol=0.10,        # equal-highs band width x A (bars reaching this far below the level touch it; at least the spread)
    sl_origin="structure",    # stop origin: structure = latest pullback low (before the last group of touches) / first = from the structure's first bar / leg = from the trough before it
    buf=1.0,            # stop/target buffer (multiples of the spread)
    rmin_c=4.0,         # min stop distance: multiples of the spread
    rmin_a=0.0,         # min stop distance: x A
    rr_min=1.0,         # min reward/risk
    tp_mode="nearest",  # nearest: nearest 1h level only (skip if RR too low) / next: first level with enough RR
    rr_far=3.5,         # if RR to the nearest 1h level exceeds this, treat it as too far and use the default multiple
    rr_default=2.0,     # target (x R) when there is no 1h level above
    lvl_k=3, lvl_n=360,  # 1h target levels: pivot bars on each side, bars to look back
    tp_eq=True,         # add earlier 1h EQ levels (including broken ones) as target candidates
    be=0.8,             # open profit (x R) that moves the stop to breakeven; None = off
    horizon_h=24,       # max holding time (hours)
    htf_sec=3600,       # higher-timeframe bar length (s); t0 = break bar start + this. 14400 in the 4h trial (2026-11-25)
    ny_block=(12, 17),  # skip breaks confirmed in these New York hours [start, end); None = off
    tp_near_a=0.0,      # (tried, not adopted) only 1h pivots farther than this x A from entry cap the target; 0.15 removed the 'left wick makes RR too low' case on XAUUSD 05-27 21:00
    tp_near_struct=True,  # only 1h pivots beyond the 1-minute band just broken (line + band width) cap the target; pivots at that height are part of the band being broken. v1.7; False = v1.6
    retest_tol=0.15,    # after a retest of the 1h band (L +/- this x A), use only structures touched again after it; None = off (v1.4)
    # --- 1-minute execution v2 candidate (2026-11-22, docs/algorithms/exec-1m-v2.md); used when struct="v2". a = lower-timeframe ATR(14)
    struct="v17",       # v17: eq_structure (v1.3-1.7) / v2: eq_structure_v2 / v21: eq_structure_v21 / eq17 / r6m
    v2_pre=30,          # M1: look for the line from this many minutes before the close
    v2_tol=0.6,         # M2: touch band x a
    v2_bounce=1.0,      # M3: rebound size x a
    v2_span=3,          # M3: minutes between first and last touch
    v2_piv=1,           # M3: rebound pivot bars on each side
    v2_post=True,       # M4: after the close, price must rebound and touch again
    v2_burst=5.0,       # X8: skip if the trigger bar's range exceeds this x a; None = off
    v2_sl_piv=2,        # S: stop origin = the trough (this many bars each side) just before the trigger
    v2_sl_buf=0.3,      # S: stop buffer x a (added to the spread)
    v2_sl_from="pivot",  # S: stop origin: pivot = trough before the trigger / range = lowest low from the 1-minute line's first reaction to the trigger (trader's idea, 2026-11-25)
    v21_body=True,      # v21: also try aligned body tops as lines; pick the height where more bars align than at the wick tips (trader: XAUUSD 11-17)
    v21_body_win=2.0,   # v21: search width for a body line (within this x a of the wick line); XAUUSD 11-17 needed 1.43a
    # --- eq17 (2026-11-24, trader's idea): run the 1h v1.7 EQ detection (eqlevel.break_at) on 1-minute bars and
    #     enter on a 1-minute EQ break within window_min of the close. ATR and bar counts are 1-minute; stop, spike
    #     filter and RR as in v2.1 (v2_sl_piv, v2_sl_buf, v2_burst)
    eq17=None,          # overrides for eqlevel.P_EQ (dict); None = unchanged
    r6m=None,           # r6m (2026-11-24, trader's idea): run the R6 v1.1 1h detection (eqrebound) on 1-minute bars and enter on a
                        #   same-direction 1-minute R6 break within window_min. Overrides eqrebound.P_REB6 (dict). Stop etc. as v2.1
    r6m_warm=200,       # r6m: start the 1-minute detector this many bars before the close (swings live 160 bars; warms up the state)
    sl_min=None,        # minimum stop per symbol (symbol -> price distance; run.py copies it to sl_min_abs). 2026-11-24 trader: XAUUSD $8, EURUSD 4 pips
    sl_min_abs=None,    # this event's minimum stop (price). A narrower structural stop is widened to it (not skipped); None = off
    tp_cap=None,        # target cap x R (R6 v1.1 default 3, 2026-11-24); None = off
)


def orient(o: np.ndarray, h: np.ndarray, l: np.ndarray, c: np.ndarray, d: int
           ) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Align direction (shorts are mirrored); returns (O, H, L, C)."""
    if d == 1:
        return o, h, l, c
    return -o, -l, -h, -c


def ny_hour(t: float) -> int:
    """Hour on the New York clock."""
    return dt.datetime.fromtimestamp(int(t), NY).hour


def eq_structure(H: np.ndarray, Bt: np.ndarray, Lw: np.ndarray, C: np.ndarray, lo: int, j: int, sep: int,
                 bw: float, depth: float, form: int, floor: float = -np.inf,
                 fresh: int = -1) -> tuple[float, int, int] | None:
    """Lower-timeframe equal highs visible at bar j (using bars up to j-1), searched from `lo`. v1.3.

    Returns (level, first touch bar, stop-origin bar) or None.

    candidate L    : any high in the window above `floor` and at or above the previous close
                     (it need not be a pivot).
    formation      : starts after the last bar in the window that closed above L + depth.
                     Levels formed in fewer than `form` bars are skipped (a small shelf in the
                     middle of a range that was just closed through is not a level to trade).
                     A close only slightly above L (within depth) does not end the formation.
    touch          : a bar in the formation whose high or body top lies in the band (L - bw .. L).
                     If the body stopped in the band, the wick may exceed L.
    condition      : >= 2 touches, first and last >= sep bars apart, with a pullback whose low
                     is <= L - depth in between (stopped once, pushed back, reached again).
                     Also >= 2 bars with highs in L - bw/2 .. L, >= sep bars apart (two highs
                     really line up at that height; no line at a lone wick tip).
    after a retest : skip levels with no high at that height (upper half of the band) at or
                     after bar `fresh`, the last bar that returned to the 1h level's band after
                     the close (v1.4). Once price has retested the 1h level, structure touched
                     only before that is no longer the level to trade (the trader's feedback:
                     EURUSD 05-22 06:00, entering on the 1.1603 equal lows formed after the retest).
    choice         : the highest qualifying level (trade the edge of the range that stopped price
                     repeatedly, not a shelf inside it).
    stop origin    : the last bar of the group of touches before the final group (groups are
                     separated by bars whose highs miss the band). The lowest low after it is the
                     "latest pullback low". With a single group, the first touch bar.
    """
    lo = max(lo, 0)
    if j - lo < 3:
        return None
    ref = max(floor, C[j - 1])
    cand = {float(v) for v in H[lo:j] if v >= ref}
    for L in sorted(cand, reverse=True):
        over = np.nonzero(C[lo:j] > L + depth)[0]
        start = lo + int(over[-1]) + 1 if len(over) else lo
        if len(over) and j - start < form:
            continue
        h, bt, lw = H[start:j], Bt[start:j], Lw[start:j]
        zone = L - bw
        tq = np.nonzero(((h >= zone) & (h <= L)) | ((bt >= zone) & (bt <= L)))[0]
        if len(tq) < 2 or tq[-1] - tq[0] < sep or lw[tq[0]:tq[-1] + 1].min() > L - depth:
            continue
        eqh = np.nonzero((h >= L - bw / 2) & (h <= L))[0]      # highs at about the height of L (upper half of the band)
        if len(eqh) < 2 or eqh[-1] - eqh[0] < sep:
            continue
        if start + eqh[-1] < fresh:                            # no high at that height after the retest (v1.4)
            continue
        clear = np.nonzero(h < zone)[0]
        clear = clear[clear < tq[-1]]
        org = tq[0]
        if len(clear) and clear[-1] > tq[0]:                 # clear bars before the last group: the touch just before them is the origin
            prev = tq[tq < clear[-1]]
            org = prev[-1]
        return L, int(start + tq[0]), int(start + org)
    return None


def atr_ltf(H: np.ndarray, L_: np.ndarray, C: np.ndarray, j: int, n: int = 14) -> float:
    """Lower-timeframe ATR over the n bars before bar j (excluding j)."""
    q = np.arange(max(1, j - n), j)
    tr = np.maximum(H[q] - L_[q], np.maximum(np.abs(H[q] - C[q - 1]), np.abs(L_[q] - C[q - 1])))
    return float(tr.mean())


def eq_structure_v2(H: np.ndarray, L_: np.ndarray, j0: int, j: int, lo: int, a: float, tol: float,
                    bounce: float, span: int, piv: int, post: bool = True) -> tuple[float, int] | None:
    """Lower-timeframe equal highs visible at bar j (bars up to j-1); v2 candidate (docs/algorithms/exec-1m-v2.md).

    Returns (level, first touch bar) or None.

    M1 line   : the highest high x from `lo` (v2_pre minutes before the close) to j-1, the edge of the current range.
    M2 touch  : bars whose high is >= x - tol.
    M3 rebound: touches that are pivots (piv bars each side, ties allowed) are rebound candidates;
                two pivots are separate rebounds if the low between them reaches x - bounce.
                Needs >= 2 rebounds with first and last touch >= span bars apart (no line at a single high).
    M4 retest : after the close (j0), a bar whose low reaches x - bounce, followed by another touch.
    """
    if j <= j0 or j - lo < 3:
        return None
    x = float(H[lo:j].max())
    tq = np.nonzero(H[lo:j] >= x - tol)[0] + lo
    if len(tq) < 2 or tq[-1] - tq[0] < span:
        return None
    vis = 0
    prev = None
    for i in tq:
        if i - piv < 0 or i + piv >= j:
            continue
        if H[i] < H[i - piv:i].max() or H[i] < H[i + 1:i + piv + 1].max():
            continue
        if prev is None or L_[prev + 1:i].min(initial=np.inf) <= x - bounce:
            vis += 1
        prev = i
    if vis < 2:
        return None
    if post:
        ok = False
        for p_ in range(j0, j):
            if L_[p_] <= x - bounce and (tq > p_).any():
                ok = True
                break
        if not ok:
            return None
    return x, int(tq[0])


def eq_structure_v21(H: np.ndarray, Bt: np.ndarray, L_: np.ndarray, C: np.ndarray, j0: int, j: int, lo: int,
                     a: float, tol: float, bounce: float, span: int, piv: int, post: bool = False,
                     body: bool = True, body_win: float = 2.0) -> tuple[float, int] | None:
    """v2.1 (2026-11-22, reflecting the trader's answers; docs/algorithms/exec-1m-v2.md). Returns (level, first touch bar) or None.

    Differences from v2:
      - The line need not be the range edge. Highs and body tops in the window (lo .. j-1) are
        tried from the top down, and the first height that forms equal highs (>= 2 rebounds) is
        used; a lone spike high is skipped. Formation starts after the last bar that closed above
        that height (lines already broken are not used).
      - Body alignment (body=True): among body-top lines within body_win x a below the wick line,
        take the one with the most aligned bars if it beats the wick line.
      - M4 (retest after the close) is off by default (trader: a clean line formed before the
        close and broken after it is a valid entry).
    """
    if j < j0 or j - lo < 3:      # start at the first bar after the close (j0); breaking a pre-close line right away is fine (decision X2-4)
        return None
    cand = sorted({float(v) for v in H[lo:j]} | ({float(v) for v in Bt[lo:j]} if body else set()), reverse=True)

    def check(x: float, use_body: bool) -> tuple[int, int] | None:
        over = np.nonzero(C[lo:j] > x)[0]
        st = lo + int(over[-1]) + 1 if len(over) else lo
        ref = Bt if use_body else H
        tq = np.nonzero(ref[st:j] >= x - tol)[0] + st
        tq = tq[ref[tq] <= x + 1e-12] if use_body else tq
        if len(tq) < 2 or tq[-1] - tq[0] < span:
            return None
        vis = 0
        prev: int | None = None
        for i in tq:
            if i - piv < 0 or i + piv >= j:
                continue
            if ref[i] < ref[i - piv:i].max() or ref[i] < ref[i + 1:i + piv + 1].max():
                continue
            if prev is None or L_[prev + 1:i].min(initial=np.inf) <= x - bounce:
                vis += 1
            prev = int(i)
        if vis < 2:
            return None
        if post and not any(L_[p_] <= x - bounce and (tq > p_).any() for p_ in range(j0, j)):
            return None
        return len(tq), int(tq[0])

    for x in cand:
        r = check(x, False)
        if r is None:
            continue
        best = (x, r)
        if body:                                         # body-top line of the same group (within body_win x a of the wick line)
            for xb in sorted({float(v) for v in Bt[lo:j]}, reverse=True):   # body-top values only
                if x - body_win * a < xb < x:
                    rb = check(xb, True)
                    if rb is not None and rb[0] > best[1][0]:
                        best = (xb, rb)
        return best[0], best[1][1]
    return None


def leg_origin(L_: np.ndarray, b1: int, j: int, k: int, lo: int) -> int:
    """Most recent confirmed trough (k bars each side, right side complete by j-1) at or before b1,
    the structure's first bar: the origin of the leg that built the equal highs. b1 if none back to lo."""
    for q in range(b1, max(lo, k) - 1, -1):
        if q + k <= j - 1 and L_[q] <= L_[q - k:q].min() and L_[q] <= L_[q + 1:q + k + 1].min():
            return q
    return b1


def levels_1h(H1: np.ndarray, Bt1: np.ndarray, C1: np.ndarray, b: int, k: int, n: int) -> np.ndarray:
    """1-hour target levels on the long side (above price): high and body-top pivots confirmed
    before break bar b that no later close has exceeded. Returns values in ascending order."""
    out: list[float] = []
    for x in (H1, Bt1):
        for q in range(max(k, b - n), b - k):
            if x[q] >= x[q - k:q].max() and x[q] >= x[q + 1:q + k + 1].max():
                if not (C1[q + 1:b + 1] > x[q]).any():
                    out.append(float(x[q]))
    return np.array(sorted(set(out)))


def levels_eq(events: list[dict[str, Any]], c1: np.ndarray, b: int, d: int, n: int) -> np.ndarray:
    """Target levels from earlier 1-hour EQ levels, either direction (broken lines also act as support/resistance). v1.3.

    events: eqlevel.detect output (actual prices); c1: 1h closes (actual prices); b: current
    break bar; d: +1 long, -1 short. Keeps levels broken within the n bars before b that no
    later 1h close has crossed toward the target side (above, for a long).
    Returns direction-aligned values (shorts sign-flipped) in ascending order.
    """
    out: list[float] = []
    for e in events:
        if not (b - n <= e["b"] < b):
            continue
        seg = c1[e["b"] + 1:b + 1]
        if not ((seg > e["L"]).any() if d == 1 else (seg < e["L"]).any()):
            out.append(d * float(e["L"]))
    return np.array(sorted(set(out)))


def tp_levels(o1: np.ndarray, h1: np.ndarray, l1: np.ndarray, c1: np.ndarray, events: list[dict[str, Any]],
              b: int, d: int, p: dict[str, Any] | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Target candidates as (1h pivots, earlier EQ levels), direction-aligned and ascending; pass straight to simulate's `lv`.

    Nearby 1h pivots can make reward/risk too low. EQ levels count as targets only if they give
    at least the minimum RR; a line immediately beyond the entry (price is already there) is not
    treated as an obstacle.
    """
    p = p or P_EXEC
    oo, hh, _, cc = orient(o1, h1, l1, c1, d)
    a = levels_1h(hh, np.maximum(oo, cc), cc, b, p["lvl_k"], p["lvl_n"])
    return a, (levels_eq(events, c1, b, d, p["lvl_n"]) if p["tp_eq"] else np.array([]))


def simulate(t: np.ndarray, O: np.ndarray, H: np.ndarray, L_: np.ndarray, C: np.ndarray, bar_min: float,
             e: dict[str, Any], lv: np.ndarray | tuple[np.ndarray, np.ndarray], spread: float, d: int,
             p: dict[str, Any] = P_EXEC) -> dict[str, Any] | None:
    """Execute one event on direction-aligned lower-timeframe bars t, O, H, L_, C.

    e: tb (break bar start), L (level), A (1h ATR), Lb (break bar low), gap. lv: levels_1h array
    or the tp_levels pair. d: +1 long, -1 short. Returns a dict (a trade when skip == ""; see
    the module docstring for the labels), or None if there are not enough bars.
    """
    nb = lambda m: max(1, math.ceil(m / bar_min))           # noqa: E731
    t0 = e["tb"] + p.get("htf_sec", 3600)
    if p["skip_gap"] and e.get("gap"):
        return dict(skip="窓")
    if p["ny_block"] and p["ny_block"][0] <= ny_hour(t0) < p["ny_block"][1]:
        return dict(skip="時間帯")
    adj = spread if d == 1 else 0.0                          # longs enter at the ask
    ex = 0.0 if d == 1 else -spread                          # shorts exit at the ask (-spread in mirrored prices)
    i0 = int(np.searchsorted(t, e["tb"]))
    j0 = int(np.searchsorted(t, t0))
    jw = int(np.searchsorted(t, t0 + p["window_min"] * 60))
    iend = int(np.searchsorted(t, t0 + p["horizon_h"] * 3600))
    lo = int(np.searchsorted(t, t0 - p["look_min"] * 60))
    if j0 >= iend - 1 or i0 >= j0:
        return None
    A, Lv = e["A"], e["L"]
    Bt = np.maximum(O, C)
    k, sep = nb(p["sw_min"]), nb(p["sep_min"])
    tol = max(spread, p["eq_tol"] * A)
    buf = p["buf"] * spread
    rmin = max(p["rmin_c"] * spread, p["rmin_a"] * A)
    seen = False
    if p.get("struct") == "eq17":                            # prepare 1-minute v1.7 EQ detection (from n+k+20 bars before the close to the end of the wait)
        from .eqlevel import P_EQ, _pivots, break_at
        q_eq = dict(P_EQ, **(p.get("eq17") or {}))
        s0, s1 = max(0, j0 - q_eq["n"] - q_eq["k"] - 20), min(jw, iend - 1)
        Hs, Bs, Cs, Os = H[s0:s1], Bt[s0:s1], C[s0:s1], O[s0:s1]
        sp = [(x, _pivots(x, q_eq["k"])) for x in {"wick": [Hs], "body": [Bs], "both": [Hs, Bs]}[q_eq["line"]]]
    if p.get("struct") == "r6m":                             # 1-minute R6 detection, stepped bar by bar from r6m_warm bars before the close to the end of the wait
        from .eqrebound import P_REB6, _atr, _run
        q_r6 = dict(P_REB6, **(p.get("r6m") or {}))
        s0, s1 = max(0, j0 - p["r6m_warm"]), min(jw, iend - 1)
        A1 = _atr(H[s0:s1], L_[s0:s1], C[s0:s1])
        brk = {b_ + s0: (top, f1 + s0) for b_, top, f1, _f2, _bot in _run(t[s0:s1], O[s0:s1], H[s0:s1], L_[s0:s1], C[s0:s1], A1, q_r6)}
    rt = -1                                                  # last bar after the close that came back to the 1h level band (retest)
    for j in range(j0, min(jw, iend - 1)):
        if L_[j] < e["Lb"]:
            return dict(skip="否定")
        if p.get("retest_tol") is not None and j > j0 and L_[j - 1] <= Lv + p["retest_tol"] * A:
            rt = j - 1
        if p.get("struct") == "r6m":
            a = atr_ltf(H, L_, C, j)
            r6 = brk.get(j)
            eq = None if r6 is None else (r6[0], r6[1], r6[1])  # line, first swing (start of the window for the stop trough)
            tol = max(spread, 0.15 * a)                         # band width for the target floor (the band just broken); 0.15a as in eq17
        elif p.get("struct") == "eq17":
            a = atr_ltf(H, L_, C, j)                          # 1-minute ATR up to j-1 (same as eqlevel's atr[b-1])
            e1 = break_at(Hs, Bs, Cs, Os, sp, a, j - s0, q_eq)
            eq = None if e1 is None else (e1["L"], e1["first"] + s0, e1["first"] + s0)
            tol = max(spread, q_eq["tol"] * a)
        elif p.get("struct", "v17") in ("v2", "v21"):
            a = atr_ltf(H, L_, C, j)
            lo2 = int(np.searchsorted(t, t0 - p["v2_pre"] * 60))
            if p["struct"] == "v2":
                eq2 = eq_structure_v2(H, L_, j0, j, lo2, a, p["v2_tol"] * a, p["v2_bounce"] * a, nb(p["v2_span"]),
                                      p["v2_piv"], p["v2_post"])
            else:
                eq2 = eq_structure_v21(H, Bt, L_, C, j0, j, lo2, a, p["v2_tol"] * a, p["v2_bounce"] * a,
                                       nb(p["v2_span"]), p["v2_piv"], p["v2_post"], p["v21_body"], p["v21_body_win"])
            eq = None if eq2 is None else (eq2[0], eq2[1], eq2[1])
            tol = max(spread, p["v2_tol"] * a)
        else:
            eq = eq_structure(H, Bt, L_, C, lo, j, sep, tol, p["eq_depth"] * A, nb(p["form_min"]), Lv, fresh=rt)
        if eq is None:
            continue
        seen = True
        lvl, b1, b2 = eq
        if C[j] <= lvl:
            continue
        entry = C[j] + adj
        wait = (t[j] + bar_min * 60 - t0) / 60
        piv, eql = lv if isinstance(lv, tuple) else (lv, np.array([]))
        floor = max(entry + p.get("tp_near_a", 0.0) * A, lvl + tol if p.get("tp_near_struct") else -np.inf)
        piv, eql = piv[piv > floor], eql[eql > entry]

        def target(R: float) -> tuple[float, str, float]:
            """Target price, its label and RR to the nearest level. Just before the nearest 1h level;
            the default multiple if there is none or it is too far (RR > rr_far). EQ levels count only
            if they give at least the minimum RR (a line right beyond the entry is skipped)."""
            ok = eql[(eql - buf - entry) / R >= p["rr_min"]]
            up = np.sort(np.concatenate([piv, ok]))
            if len(up) == 0:
                return entry + p["rr_default"] * R, "既定", float("nan")
            near = (up[0] - buf - entry) / R
            if p["tp_mode"] == "nearest":
                if near > p["rr_far"]:
                    return entry + p["rr_default"] * R, "既定（水準が遠い）", near
                return up[0] - buf, "直近（EQ の線）" if len(ok) and up[0] == ok[0] else "直近", near
            for n_, v in enumerate(up):
                if (v - buf - entry) / R >= p["rr_min"]:
                    return v - buf, "直近" if n_ == 0 else "先", near
            return up[-1] - buf, "先", near

        if p.get("struct", "v17") in ("v2", "v21", "eq17", "r6m"):
            if p["v2_burst"] is not None and H[j] - L_[j] > p["v2_burst"] * a:
                return dict(skip="急変", wait=wait)
            m = p["v2_sl_piv"]                                # most recent trough (m bars each side) before the trigger
            org: float | None = None
            if p.get("v2_sl_from", "pivot") == "range":       # lowest low from the 1-minute line's first reaction to the trigger (farthest point from the line; trader's idea 2026-11-25)
                org = L_[b1:j + 1].min()
            for q in range(j - m, b1, -1):
                if org is not None:
                    break
                if L_[q] <= L_[q - m:q].min() and L_[q] <= L_[q + 1:q + m + 1].min():
                    org = L_[q]
                    break
            if org is None:
                org = L_[b1:j + 1].min()
            s_org = org - buf - p["v2_sl_buf"] * a
        elif p["sl_origin"] == "leg":
            p0 = leg_origin(L_, b1, j, k, lo)                  # trough before the structure, inclusive
            s_org = L_[p0:j + 1].min() - buf
        else:
            p0 = (b1 if p["sl_origin"] == "first" else b2) + 1   # from the bar after the touch (the touch bar itself may be the rally bar)
            s_org = L_[p0:j + 1].min() - buf                   # origin: beyond the latest pullback low
        pk = i0 + int(np.argmax(H[i0:j0]))
        s_lvl = min(Lv, L_[pk:j + 1].min()) - buf              # beyond the level: beyond the 1h level (and lows since the break bar's high)
        smin = max(p["sl_min_abs"], rmin) if p.get("sl_min_abs") else None
        if smin is not None:                                   # minimum distance: widen a narrow structural stop to the minimum from entry
            sl, sl_type = (s_org, "起点") if entry - s_org >= smin else (entry - smin, "最低幅")
        elif entry - s_org >= rmin:
            sl, sl_type = s_org, "起点"
        elif entry - s_lvl >= rmin:
            sl, sl_type = s_lvl, "水準の外"
        else:
            return dict(skip="SL近すぎ", wait=wait)
        R = entry - sl
        tp, tp_type, rr_near = target(R)
        if p.get("tp_cap") and (tp - entry) / R > p["tp_cap"]:
            tp, tp_type = entry + p["tp_cap"] * R, "上限"
        rr = (tp - entry) / R
        base = dict(wait=wait, entry=entry, sl=sl, tp=tp, R=R, rr=rr, sl_type=sl_type, tp_type=tp_type,
                    r_atr=R / A, spread_r=spread / R, eq=lvl, rr_near=rr_near)
        if rr < p["rr_min"]:
            return dict(skip="RR不足", **base)
        cur, res, mfe = sl, "期限", 0.0
        out: float | None = None
        q = j
        for q in range(j + 1, iend):
            lo_, hi_ = L_[q] + ex, H[q] + ex
            if lo_ <= cur:
                out, res = min(cur, O[q] + ex), ("SL" if cur == sl else "BE")
                break
            if hi_ >= tp:
                out, res = tp, "TP"
                break
            mfe = max(mfe, (hi_ - entry) / R)
            if p["be"] is not None and mfe >= p["be"]:
                cur = entry
        if out is None:
            out = C[iend - 1] + ex
        return dict(skip="", j=j, net=(out - entry) / R, res=res, mfe=mfe, hold=(t[min(q, iend - 1)] - t[j]) / 60, **base)
    return dict(skip="タイムアウト" if seen else "構造なし")
