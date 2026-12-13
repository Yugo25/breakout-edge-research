"""Detection of AOIs (price zones where reactions cluster) and their break events.

Detection version 7 is the default; version 6 can be reproduced with PARAMS_V6.
The specification, and which trader judgment each rule came from, are in
docs/algorithms/aoi-detection.md. Only data up to the decision time t = one bar before
the break bar b are used. Comments describe upside breaks (longs); downside breaks
(shorts) are the mirror image.

Flow:
    find_reactions  list all reactions (a high followed by a drop of theta x ATR) over the whole history
    detect          for every bar b, group reactions by price (groups_of), build an AOI from each
                    group (zone_candidate), and keep the ones that bar b breaks as events
    mark_chain      flag events that follow a same-direction event within the observation window
"""
from __future__ import annotations

import bisect
import datetime as dt
import random
import statistics as st
from collections.abc import Iterable, Sequence
from typing import Any

from .data import atr_series
from .splits import split_of

Bar = dict[str, Any]
Reaction = dict[str, Any]

VERSION = 7      # version of the default PARAMS. RP-001 to RP-003 results were produced with version 6 (PARAMS_V6)
VERSION_V6 = 6

PARAMS_V6: dict[str, Any] = dict(
    k=3,             # reaction: a high above the k bars to its left (a low below them)
    theta=1.0,       # reaction: price drops theta x ATR before exceeding that high
    react_look=30,   # bars to look for the drop
    w=0.5,           # AOI: reaction highs within w x ATR of each other form one AOI
    overshoot=1.0,   # wick reaction: a high within overshoot x ATR above the AOI top whose body top is <= top + ext x ATR
    near_look=20,    # bars before the first reaction used to measure the nearest high above (recorded only)
    near=1.0,        # a stronger AOI just above: within near x ATR of the top (recorded only)
    ext=0.1,         # break: the close exceeds the AOI top by ext x ATR or more
    body_tol=0.3,    # body break: max(open, close) exceeds top + body_tol x ATR
    form_min=10,     # formation time (bars from the first reaction to the break bar)
    form_max=50,
    lookback=150,    # bars to look back for reactions
    min_react=2,     # minimum number of reactions (not counting wick reactions)
    horizon=20,      # outcome window; used for purging at period boundaries and for chain flags, not for the AOI definition
    brk=None,        # minimum close penetration for a break (x ATR). None means ext (version 6). Used by RP-003 variants
    brk_price=None,  # minimum penetration from the AOI price (median reaction) (x ATR). None = not used (version 6). RP-003 §5b
)

# Version 7 (2026-11-06): the rule fixed by aligning the break definition with the trader's
# judgments in RP-003 §5b. A break needs the close beyond the zone edge AND at least
# 0.32 x ATR beyond the AOI price (median of the reactions). Otherwise identical to version 6.
PARAMS_V7: dict[str, Any] = dict(PARAMS_V6, brk=0.0, brk_price=0.32)
PARAMS_BREAK_V1 = PARAMS_V7      # name used in RP-003's final check
PARAMS = PARAMS_V7


def brk_of(p: dict[str, Any]) -> float:
    """Minimum close penetration (x ATR) that counts as a break (and as a body break)."""
    return float(p["ext"] if p.get("brk") is None else p["brk"])


def body_hi(x: Bar) -> float:
    """Top of the candle body."""
    return max(x["o"], x["c"])


def body_lo(x: Bar) -> float:
    """Bottom of the candle body."""
    return min(x["o"], x["c"])


def find_reactions(bars: Sequence[Bar], atr: Sequence[float | None],
                   p: dict[str, Any] = PARAMS) -> list[Reaction]:
    """All reactions, ordered by the bar that confirms them.

    Each is dict(conf=confirming bar, bar=bar of the high, price, body=body edge, kind).
    A reaction is a high above the k bars to its left from which price drops theta x ATR
    before exceeding it. It is confirmed by the bar that completes the drop (no waiting for
    bars on the right). kind is 'H' for highs, 'L' for lows.
    """
    k, n = p["k"], len(bars)
    out: list[Reaction] = []
    for i in range(k, n):
        A = atr[i]
        if not A:
            continue
        x = bars[i]
        for kind in ("H", "L"):
            if kind == "H" and not x["h"] > max(bars[j]["h"] for j in range(i - k, i)):
                continue
            if kind == "L" and not x["l"] < min(bars[j]["l"] for j in range(i - k, i)):
                continue
            price = x["h"] if kind == "H" else x["l"]
            body = body_hi(x) if kind == "H" else body_lo(x)
            for j in range(i + 1, min(n, i + 1 + p["react_look"])):
                y = bars[j]
                if kind == "H":
                    if y["h"] > price:
                        break
                    if y["l"] <= price - p["theta"] * A:
                        out.append(dict(conf=j, bar=i, price=price, body=body, kind=kind))
                        break
                else:
                    if y["l"] < price:
                        break
                    if y["h"] >= price + p["theta"] * A:
                        out.append(dict(conf=j, bar=i, price=price, body=body, kind=kind))
                        break
    return sorted(out, key=lambda r: r["conf"])


def groups_of(cand: Sequence[Reaction], A: float, p: dict[str, Any] = PARAMS) -> list[tuple[int, int]]:
    """Runs (s, e) in the price-sorted reactions `cand` that lie within w x ATR and have at least min_react members."""
    out = []
    for s in range(len(cand)):
        e = s
        while e + 1 < len(cand) and cand[e + 1]["price"] - cand[s]["price"] <= p["w"] * A:
            e += 1
        if e - s + 1 >= p["min_react"]:
            out.append((s, e))
    return out


def close_line(edge: float, d: int, A: float, p: dict[str, Any] = PARAMS,
               price: float | None = None) -> float:
    """Close level that counts as a break: edge + brk x ATR; with brk_price, the farther of that and AOI price + brk_price x ATR."""
    line = edge + d * brk_of(p) * A
    if p.get("brk_price") is not None and price is not None:
        alt = price + d * p["brk_price"] * A
        line = max(line, alt) if d == 1 else min(line, alt)
    return line


def beyond(bars: Sequence[Bar], q: int, edge: float, d: int, A: float, p: dict[str, Any] = PARAMS,
           price: float | None = None) -> bool:
    """Is bar q beyond the AOI on a body basis? The close passes the break line (close_line),
    or the body passes edge + max(body_tol, brk) x ATR.

    brk defaults to ext (version 6). In RP-003 variants, bars penetrating less than brk count
    as "not broken yet". Versions using brk_price (RP-003 §5b) also require the close to
    clear the AOI price by that margin (pass `price`).
    """
    x = bars[q]
    kb = max(p["body_tol"], brk_of(p))
    line = close_line(edge, d, A, p, price)
    if d == 1:
        return bool(x["c"] > line or body_hi(x) > edge + kb * A)
    return bool(x["c"] < line or body_lo(x) < edge - kb * A)


def zone_candidate(bars: Sequence[Bar], A: float, cand: Sequence[Reaction], s: int, e: int,
                   groups: Sequence[tuple[int, int]], d: int, b: int,
                   p: dict[str, Any] = PARAMS) -> dict[str, Any] | None:
    """Build the AOI from the group cand[s:e+1] that bar b breaks; None if any condition fails."""
    grp, others = list(cand[s:e + 1]), list(cand[:s]) + list(cand[e + 1:])
    tol = p["ext"] * A

    # 1. Reset: reactions before the last bar that went beyond the AOI on a body basis
    #    belong to a different, already-broken AOI and are dropped.
    edge0 = grp[-1]["price"] if d == 1 else grp[0]["price"]
    price0 = st.median(r["price"] for r in grp)          # only used by brk_price versions (median before the reset)
    reset = max(0, b - p["lookback"])
    for q in range(b - 1, reset - 1, -1):
        if beyond(bars, q, edge0, d, A, p, price0):
            reset = q + 1
            break
    grp = [r for r in grp if r["bar"] >= reset]
    others = [r for r in others if r["bar"] >= reset]
    if len(grp) < p["min_react"]:              # the AOI itself must stand on reactions inside its top and bottom
        return None

    # 2. AOI range, plus wick reactions (within overshoot x ATR above the top, body within top + ext x ATR)
    top, bot = max(r["price"] for r in grp), min(r["price"] for r in grp)
    if d == 1:
        edge = top
        extra = [r for r in others if top < r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol]
    else:
        edge = bot
        extra = [r for r in others if bot - p["overshoot"] * A <= r["price"] < bot and r["body"] >= bot - tol]
    rs = sorted(grp + extra, key=lambda r: r["bar"])
    first = rs[0]["bar"]
    price = st.median(r["price"] for r in rs)            # AOI price: median of reactions, wick reactions included

    # 3. Formation: 10-50 bars from the first reaction after the reset. Excluded if price also
    #    reacted at this AOI's price more than 50 bars back.
    if not (p["form_min"] <= b - first <= p["form_max"]):
        return None
    for r in others:
        if r["bar"] >= b - p["form_max"]:
            continue
        if d == 1 and top - p["w"] * A <= r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol:
            return None
        if d == -1 and bot - p["overshoot"] * A <= r["price"] <= bot + p["w"] * A and r["body"] >= bot - tol:
            return None

    # 4. Break: the close passes the break line (edge + ext x ATR by default; close_line)
    c = bars[b]["c"]
    lim = edge + d * tol
    brk_line = close_line(edge, d, A, p, price)
    if not (c > brk_line if d == 1 else c < brk_line):
        return None

    # 5. Validity: from the first reaction to the bar before the break, no bar went beyond the breaking edge on a body basis
    span = range(first, b)
    if any(beyond(bars, q, edge, d, A, p, price) for q in span):
        return None

    # 6. Variables recorded for analysis only
    stronger = False      # is there an unbroken AOI just above with as many or more reactions?
    for s2, e2 in groups:
        if (s2, e2) == (s, e) or e2 - s2 < e - s:
            continue
        top2, bot2 = cand[e2]["price"], cand[s2]["price"]
        if d == 1 and top < bot2 <= top + p["near"] * A and c <= top2 + tol:
            stronger = True
        if d == -1 and bot - p["near"] * A <= top2 < bot and c >= bot2 - tol:
            stronger = True
    if d == 1:            # touches: bars that reached the AOI without going beyond it on a body basis
        touches = [q for q in span if bars[q]["h"] >= bot and body_hi(bars[q]) <= lim]
    else:
        touches = [q for q in span if bars[q]["l"] <= top and body_lo(bars[q]) >= lim]
    pre = range(max(0, first - p["near_look"]), first)   # distance to the high/close before the first reaction
    if d == 1:
        near_ext = (max(bars[q]["h"] for q in pre) - edge) / A
        near_close = (max(bars[q]["c"] for q in pre) - edge) / A
    else:
        near_ext = (edge - min(bars[q]["l"] for q in pre)) / A
        near_close = (edge - min(bars[q]["c"] for q in pre)) / A
    return dict(top=top, bot=bot, rs=rs, n_core=len(grp), first=first, touches=touches, stronger=stronger,
                near_ext=near_ext, near_close=near_close)


def detect(bars: Sequence[Bar], atr: Sequence[float | None], reactions: Sequence[Reaction],
           p: dict[str, Any] = PARAMS, b_range: Iterable[int] | None = None) -> list[dict[str, Any]]:
    """Break events. With b_range, only those bars are tested (used by the look-ahead check).

    When one bar breaks several AOIs, the one with the most reactions, then the narrowest, is kept.
    """
    confs = [r["conf"] for r in reactions]
    events = []
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    for b in rng:
        t = b - 1
        A = atr[t]
        if not A:
            continue
        upto = reactions[:bisect.bisect_right(confs, t)]      # reactions confirmed by t, in confirmation order
        best: tuple[tuple[int, float], int, dict[str, Any]] | None = None
        for d, kind in ((1, "H"), (-1, "L")):
            cand = [r for r in upto if r["kind"] == kind and b - p["lookback"] <= r["bar"]]
            if len(cand) < p["min_react"]:
                continue
            cand.sort(key=lambda r: r["price"])
            groups = groups_of(cand, A, p)
            for s, e in groups:
                z = zone_candidate(bars, A, cand, s, e, groups, d, b, p)
                if z is None:
                    continue
                key = (len(z["rs"]), -(z["top"] - z["bot"]))
                if best is None or key > best[0]:
                    best = (key, d, z)
        if best is None:
            continue
        _, d, z = best
        prices = [r["price"] for r in z["rs"]]
        events.append(dict(
            b=b, time_utc=dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            dir="long" if d == 1 else "short", split=split_of(bars, b, p["horizon"]),
            zone_price=st.median(prices), zone_top=z["top"], zone_bot=z["bot"], atr=A,
            n_react=len(z["rs"]), n_overshoot=len(z["rs"]) - z["n_core"], n_touch=len(z["touches"]),
            touch_bars=z["touches"], density_atr=st.pstdev(prices) / A,
            formation=b - z["first"], first_react=z["first"],
            near_extreme_atr=z["near_ext"], near_close_atr=z["near_close"], stronger_above=z["stronger"],
            reactions=[dict(bar=r["bar"], price=r["price"], confirmed=r["conf"]) for r in z["rs"]],
        ))
    return events


def mark_chain(events: list[dict[str, Any]], horizon: int) -> list[dict[str, Any]]:
    """Set chain=True when a same-direction event occurred within `horizon` bars before (uses earlier events only)."""
    last: dict[str, int] = {}
    for e in events:
        e["chain"] = e["b"] - last.get(e["dir"], -10**9) <= horizon
        last[e["dir"]] = e["b"]
    return events


def detect_events(bars: Sequence[Bar], p: dict[str, Any] = PARAMS
                  ) -> tuple[list[dict[str, Any]], list[float | None], list[Reaction]]:
    """Break events over the whole history; returns (events, atr, reactions)."""
    atr = atr_series(bars, 14)
    reactions = find_reactions(bars, atr, p)
    return mark_chain(detect(bars, atr, reactions, p), p["horizon"]), atr, reactions


def check_lookahead(bars: Sequence[Bar], events: Sequence[dict[str, Any]], n: int = 50,
                    p: dict[str, Any] = PARAMS, seed: int = 1) -> int:
    """Rebuild n random events from data truncated at their break bar and count those that differ.

    A non-zero result means the detection used information from after the break bar.
    """
    rnd = random.Random(seed)
    ng = 0
    for ev in rnd.sample(list(events), min(n, len(events))):
        b = ev["b"]
        cut = bars[:b + 1]
        atr = atr_series(cut, 14)
        re_ev = detect(cut, atr, find_reactions(cut, atr, p), p, b_range=[b])
        same = re_ev and all(re_ev[0][key] == ev[key] for key in
                             ("dir", "zone_top", "zone_bot", "n_react", "formation"))
        ng += not same
    return ng
