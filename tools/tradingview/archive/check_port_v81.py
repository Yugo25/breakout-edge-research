"""aoi_break_v81.pine の処理の順序を Python で書き写し、studies/06-aoi-v8-detection/pipeline/tip_aoi.py の detect と同じ事象になるかを確かめる。
Pine の文法の検査ではない。

使い方: python3 tools/tradingview/archive/check_port_v81.py [銘柄 ...]   （data/ohlcv-oanda-2026-11/ の1h足）
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "studies/05-trade-journal/pipeline"))
sys.path.insert(0, str(ROOT / "studies/06-aoi-v8-detection/pipeline"))
from common import load  # noqa: E402

import tip_aoi as T  # noqa: E402
from breakout.aoi import PARAMS_V7, find_reactions  # noqa: E402
from breakout.data import atr_series  # noqa: E402

P = T.PARAMS
TOLT, TOLB, SWW, AWAY, TIP, BRK, WPOKE = (P[k] for k in ("tol_touch", "tol_body", "swing_w", "away", "tip", "brk", "w_poke"))
MIN_REACT, MIN_TIPS, FORM_MIN, FORM_MAX, LOOKBACK, NEAR = (P[k] for k in ("min_react", "min_tips", "form_min", "form_max", "lookback", "near"))


def pine(bars):
    atr = atr_series(bars, 14)
    rx = find_reactions(bars, atr, PARAMS_V7)
    kind = {1: "H", -1: "L"}

    def hiQ(q, d):
        return bars[q]["h"] if d == 1 else -bars[q]["l"]

    def bodyQ(q, d):
        x = bars[q]
        return max(x["o"], x["c"]) if d == 1 else -min(x["o"], x["c"])

    def closeQ(q, d):
        return d * bars[q]["c"]

    def swing_flags(b, d):
        f = [False] * (LOOKBACK + 2)
        for r in rx:
            if r["kind"] == kind[d] and r["conf"] <= b - 1 and r["bar"] >= b - LOOKBACK - 1:
                f[b - r["bar"]] = True
        return f

    def line_state(L, d, A, b, swf):
        lo = max(0, b - LOOKBACK)
        r = lo - 1
        for q in range(b - 1, lo - 1, -1):
            if closeQ(q, d) > L + BRK * A or bodyQ(q, d) > L + BRK * A:
                r = q
                break
        q0 = next((q for q in range(r + 1, b) if hiQ(q, d) < L - AWAY * A), b)
        nr = nt = nb = np_ = 0
        first = None
        for q in range(r + 1, b):
            bh = bodyQ(q, d)
            if bh > L + TOLB * A:
                np_ += 1
                continue
            h = hiQ(q, d)
            if (q > q0 and h >= L - TOLT * A) or (swf[b - q] and h >= L - SWW * A):
                nr += 1
                first = q if first is None else first
                nt += abs(h - L) <= TIP * A
                nb += abs(bh - L) <= TIP * A
        return nr >= MIN_REACT and nt >= MIN_TIPS, nr, nt, nb, np_, first

    def kept_lines(b, d, A, lo_L, hi_L):
        swf = swing_flags(b, d)
        cands = []
        for q in range(b - FORM_MAX, b):
            for v in (hiQ(q, d), bodyQ(q, d)):
                if lo_L <= v <= hi_L and v not in cands:
                    cands.append(v)
        cands.sort()
        S = []
        for L in cands:
            ok, nr, nt, nb, np_, first = line_state(L, d, A, b, swf)
            if ok and b - first <= FORM_MAX:
                S.append(dict(L=L, nr=nr, nt=nt, nb=nb, np=np_, f=first, k=nt - WPOKE * np_))
        used, K = [False] * len(S), []
        for _ in range(len(S)):
            bi = -1
            for j in range(len(S)):
                if not used[j]:
                    if bi < 0 or S[j]["k"] > S[bi]["k"] or (S[j]["k"] == S[bi]["k"] and S[j]["nb"] > S[bi]["nb"]):
                        bi = j
            used[bi] = True
            if all(abs(S[bi]["L"] - k["L"]) > 2 * TIP * A for k in K):
                K.append(S[bi])
        return K

    def eval_break(b, d, A):
        c = closeQ(b, d)
        M = max(bodyQ(q, d) for q in range(b - FORM_MIN, b))
        if not c > M:
            return None
        K = kept_lines(b, d, A, M - (BRK + 2 * TIP) * A, c + (NEAR + 2 * TIP) * A)
        br = [k for k in K if c > k["L"] + BRK * A and b - k["f"] >= FORM_MIN]
        if not br:
            return None
        s = min(br, key=lambda k: k["L"])
        for k in K:
            if k["L"] > s["L"] and c <= k["L"] + BRK * A and k["L"] - c <= NEAR * A and \
                    (k["k"] > s["k"] or (k["k"] == s["k"] and k["nb"] >= s["nb"])):
                return None
        return s

    out = []
    for b in range(LOOKBACK + FORM_MAX + 1, len(bars)):
        A = atr[b - 1]
        if not A:
            continue
        eL, eS = eval_break(b, 1, A), eval_break(b, -1, A)
        if eL and eS:
            d = -1 if (eS["k"], eS["nb"]) > (eL["k"], eL["nb"]) else 1
        else:
            d = 1 if eL else (-1 if eS else 0)
        if d:
            e = eL if d == 1 else eS
            out.append((b, "long" if d == 1 else "short", round(d * e["L"], 6), e["f"]))
    return out


def main():
    syms = sys.argv[1:] or ["XAUUSD", "EURUSD", "USDJPY", "NAS100USD", "GBPUSD", "JP225USD", "BTCUSD", "AUDUSD"]
    allok = True
    for sym in syms:
        bars = load(sym, "1h")
        mine = pine(bars)
        ref, _ = T.detect(bars, T.PARAMS, range(LOOKBACK + FORM_MAX + 1, len(bars)))
        ref = [(e["b"], e["dir"], round(e["L"], 6), e["first"]) for e in ref]
        ok = mine == ref
        allok &= ok
        print(f"{sym}: Pine の書き写し {len(mine)}件、tip_aoi {len(ref)}件、{'一致' if ok else '不一致'}")
        if not ok:
            print("  差:", sorted(set(mine) ^ set(ref))[:6])
    print("すべて一致" if allok else "不一致あり")


if __name__ == "__main__":
    main()
