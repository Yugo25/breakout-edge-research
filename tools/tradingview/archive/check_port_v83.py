"""aoi_break_v83.pine の処理の順序を Python で書き写し、studies/06-aoi-v8-detection/pipeline/tip_aoi.py の detect（PARAMS_V83）と同じ事象になるかを確かめる。
check_port_v82.py に、独立した反応点の規則（pointsState）を足したもの。
Pine の文法の検査ではない。

使い方: python3 tools/tradingview/archive/check_port_v83.py [--cand] [銘柄 ...]   （data/ohlcv-oanda-2026-11/ の1h足）
  --cand：まだブレイクされていない線の表示（点線）が、確定したときの実線（事象）と食い違わないかも調べる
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

P = T.PARAMS_V83
TOLT, TOLB, SWW, AWAY, TIP, BRK, WPOKE = (P[k] for k in ("tol_touch", "tol_body", "swing_w", "away", "tip", "brk", "w_poke"))
FORM_MIN, FORM_MAX, LOOKBACK, NEAR = (P[k] for k in ("form_min", "form_max", "lookback", "near"))
RESET_K, THETA_RB, MIN_REBOUND, CAND_HI = P["reset_k"], P["theta_rb"], P["min_rebound"], P["cand_hi"]
INDEP_BARS, BLANK_RATIO, BLANK_MIN, APPROACH_K = P["indep_bars"], P["blank_ratio"], P["blank_min"], P["approach_k"]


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

    def loQ(q, d):
        return bars[q]["l"] if d == 1 else -bars[q]["h"]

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
            if closeQ(q, d) > L + RESET_K * A or bodyQ(q, d) > L + RESET_K * A:
                r = q
                break
        q0 = next((q for q in range(r + 1, b) if hiQ(q, d) < L - AWAY * A), b)
        nr = nb = np_ = nreb = 0
        first = ep_first = None
        in_ep = ep_tip = False
        for q in range(r + 1, b):
            bh, h = bodyQ(q, d), hiQ(q, d)
            poke = bh > L + TOLB * A
            react = not poke and ((q > q0 and h >= L - TOLT * A) or (swf[b - q] and h >= L - SWW * A))
            np_ += poke
            if react:
                nr += 1
                if not in_ep:
                    in_ep, ep_tip, ep_first = True, False, q
                ep_tip |= abs(h - L) <= TIP * A
                nb += abs(bh - L) <= TIP * A
                if closeQ(q, d) <= L - THETA_RB * A:
                    if ep_tip:
                        nreb += 1
                        first = ep_first if first is None else first
                    in_ep = False
            elif in_ep and loQ(q, d) <= L - THETA_RB * A:
                if ep_tip:
                    nreb += 1
                    first = ep_first if first is None else first
                in_ep = False
        return nreb >= MIN_REBOUND, nr, nreb, nb, np_, first

    def points_state(L, d, A, b, swf):
        lo = max(0, b - LOOKBACK)
        r = lo - 1
        for q in range(b - 1, lo - 1, -1):
            if closeQ(q, d) > L + RESET_K * A or bodyQ(q, d) > L + RESET_K * A:
                r = q
                break
        q0 = next((q for q in range(r + 1, b) if hiQ(q, d) < L - AWAY * A), b)
        eS, eE = [], []
        in_ep = ep_tip = False
        ep_first = ep_last = None
        for q in range(r + 1, b):
            bh, h = bodyQ(q, d), hiQ(q, d)
            poke = bh > L + TOLB * A
            react = not poke and ((q > q0 and h >= L - TOLT * A) or (swf[b - q] and h >= L - SWW * A))
            if react:
                if not in_ep:
                    in_ep, ep_tip, ep_first = True, False, q
                ep_last = q
                ep_tip |= abs(h - L) <= TIP * A
                if closeQ(q, d) <= L - THETA_RB * A:
                    if ep_tip:
                        eS.append(ep_first), eE.append(ep_last)
                    in_ep = False
            elif in_ep and loQ(q, d) <= L - THETA_RB * A:
                if ep_tip:
                    eS.append(ep_first), eE.append(ep_last)
                in_ep = False
        pS, pE = [], []
        for i in range(len(eS)):
            if i == 0 or eS[i] - eE[i - 1] >= INDEP_BARS:
                pS.append(eS[i]), pE.append(eE[i])
            else:
                pE[-1] = eE[i]
        if len(pS) >= 2 and pS[-1] - pE[-2] >= max(BLANK_MIN, BLANK_RATIO * (pE[-2] - pS[0] + 1)) and b - pE[-1] <= APPROACH_K:
            pS.pop(), pE.pop()
        np_ = len(pS)
        blank = b - pE[-1] if np_ else 0
        lim = max(BLANK_MIN, BLANK_RATIO * (pE[-1] - pS[0] + 1)) if np_ else 0
        return np_ >= 2 and blank < lim, np_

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
        K = kept_lines(b, d, A, M - (RESET_K + 2 * TIP) * A, M + CAND_HI * A)
        br = [k for k in K if c > k["L"] + BRK * A and b - k["f"] >= FORM_MIN]
        if not br:
            return None
        s = min(br, key=lambda k: k["L"])
        for k in K:
            if k["L"] > s["L"] and c <= k["L"] + BRK * A and k["L"] - c <= NEAR * A and \
                    (k["k"] > s["k"] or (k["k"] == s["k"] and k["nb"] >= s["nb"])):
                return None
        if not points_state(s["L"], d, A, b, swing_flags(b, d))[0]:
            return None
        return s

    def candidate(b, d, A):
        """足 b が形成中のときの点線：形成 FORM_MIN〜FORM_MAX 本の線のうちいちばん内側の線と、実線になる終値の線（block を考えた値）。"""
        M = max(bodyQ(q, d) for q in range(b - FORM_MIN, b))
        K = kept_lines(b, d, A, M - (RESET_K + 2 * TIP) * A, M + CAND_HI * A)
        el = sorted((k for k in K if FORM_MIN <= b - k["f"] <= FORM_MAX), key=lambda k: k["L"])
        if not el:
            return None
        s0 = el[0]
        thr = s0["L"] + BRK * A
        for _ in range(20):        # 終値がここまでに、すぐ外側の同じくらい良い線が残っていれば、その線も越えるまで待つ
            blk = [k for k in K if k["L"] > s0["L"] and thr <= k["L"] + BRK * A and k["L"] - thr <= NEAR * A
                   and (k["k"] > s0["k"] or (k["k"] == s0["k"] and k["nb"] >= s0["nb"]))]
            if not blk:
                break
            thr = max(k["L"] for k in blk) + BRK * A
        # それより外側で、同じくらい良い線：終値がその線の手前 NEAR×ATR 〜 その線 + BRK×ATR に入ると、ブレイクにならない
        wall = [k for k in K if k["L"] + BRK * A >= thr and k["L"] > s0["L"]
                and (k["k"] > s0["k"] or (k["k"] == s0["k"] and k["nb"] >= s0["nb"]))]
        return s0, thr, sorted(k["L"] for k in wall), points_state(s0["L"], d, A, b, swing_flags(b, d))[0]

    out, cands = [], {}
    for b in range(LOOKBACK + FORM_MAX + 1, len(bars)):
        NEAR_ATR[b] = NEAR * atr[b - 1] if atr[b - 1] else 0
        if CAND and atr[b - 1]:
            cands[b] = {d: candidate(b, d, atr[b - 1]) for d in (1, -1)}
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
    return out, cands


CAND = False
NEAR_ATR = {}


def consistency(bars, mine, cands):
    """点線と実線の食い違い。①実線（事象）の直前に、同じ線の点線が出ていたか。②点線の線を終値が越えたのに、実線にならなかったか。"""
    ev = {b: (dr, L) for b, dr, L, _ in mine}
    n_ev = shown = 0
    miss = []
    for b, dr, L, _ in mine:
        d = 1 if dr == "long" else -1
        n_ev += 1
        c = cands.get(b, {}).get(d)
        if c and c[3] and abs(d * c[0]["L"] - L) < 1e-6 and d * bars[b]["c"] > c[1] - 1e-9:
            shown += 1
        else:
            miss.append(b)
    n_c = no_ev = 0
    other = 0
    for b, cd in cands.items():
        A = None
        for d, c in cd.items():
            if not c or not c[3] or not d * bars[b]["c"] > c[1]:     # 灰色の点線（規則を満たさない）は除く
                continue
            cc = d * bars[b]["c"]
            in_wall = any(L3 - NEAR_ATR[b] <= cc <= L3 + BRK * (NEAR_ATR[b] / NEAR) for L3 in c[2]) if NEAR else False
            if in_wall:
                continue          # 外側の線の手前で引けた（表示で知らせる）
            n_c += 1
            e = ev.get(b)
            if not e or abs(e[1] - d * c[0]["L"]) > 1e-6:
                if e and e[0] != ("long" if d == 1 else "short"):
                    other += 1
                else:
                    no_ev += 1
    return n_ev, shown, miss, n_c, no_ev, other


def main():
    syms = sys.argv[1:] or ["XAUUSD", "EURUSD", "USDJPY", "NAS100USD", "GBPUSD", "JP225USD", "BTCUSD", "AUDUSD"]
    allok = True
    global CAND
    CAND = "--cand" in sys.argv
    syms = [x for x in syms if x != "--cand"] or ["XAUUSD", "EURUSD", "USDJPY", "NAS100USD", "GBPUSD", "JP225USD", "BTCUSD", "AUDUSD"]
    for sym in syms:
        bars = load(sym, "1h")
        mine, cands = pine(bars)
        if CAND:
            n_ev, shown, miss, n_c, no_ev, other = consistency(bars, mine, cands)
            print(f"{sym}: 実線 {n_ev}件のうち、直前に同じ線の点線を越えたもの {shown}件（食い違い {len(miss)}件 {miss[:5]}）。"
                  f"点線のブレイクの線を終値が越えた（外側の線の手前で引けた回を除く）{n_c}回のうち、実線にならない {no_ev}回・反対向きの事象が優先 {other}回")
        ref, _ = T.detect(bars, P, range(LOOKBACK + FORM_MAX + 1, len(bars)))
        ref = [(e["b"], e["dir"], round(e["L"], 6), e["first"]) for e in ref]
        ok = mine == ref
        allok &= ok
        print(f"{sym}: Pine の書き写し {len(mine)}件、tip_aoi {len(ref)}件、{'一致' if ok else '不一致'}")
        if not ok:
            print("  差:", sorted(set(mine) ^ set(ref))[:6])
    print("すべて一致" if allok else "不一致あり")


if __name__ == "__main__":
    main()

