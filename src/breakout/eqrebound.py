"""1h の反発スイングの Equal High/Low（rebound-v6）と、その確定ブレイク。EQ Break R6 v1.1 の 1h の検出。

本人の TradingView のスクリプト「EQ Break R6（反発v6＋1分足執行）」（TradingView の版 2.0、`tools/tradingview/eq_break_r6_exec1m.pine`
の 1h の部分と同じ）を、同じ処理の順で写したもの（2026-11-24）。2026-11-18 に作った元の Python（eqrebound.py、P_REB6）は、
このリポジトリに入っていなかったので、Pine から作り直した。規則は `claude/eurusd-rebound-v6-frozen-2026-11-18.md` §2。
照合：`studies/09-eq-break-method/pipeline/r6_check.py`（OANDA:EURUSD 1h の検出一覧〔同 §5〕と比べる）。

足を1本ずつ確定させる形で書く（足 b の判定には、足 b までの値だけを使う）。上抜けの形で書き、下抜けは価格の符号を反転して同じ処理を通す。
"""
import numpy as np

P_REB6 = dict(
    k=2,        # 山：左右の本数（高値か実体の上端が、左右この本数の足以上）
    wm=0.85,    # ヒゲの上限 ×ATR（ヒゲが実体の上端からこれを超える足はスイングにしない）
    os=0.12,    # スイングの足の実体と線の差の上限 ×ATR
    y=0.9,      # 上がってきたこと：手前 ml 本以内に、線より y×ATR 以上下の安値
    ml=6,
    m=12,       # 反発を探す本数
    x=0.8,      # 反発：線を終値で越えないまま、終値が x×ATR 以上戻る
    x2=0.3,     # 小さい反発：終値が x2×ATR 以上戻り、
    H=5,        #   次に線を終値で越えるのが H 本目以降
    g=0.35,     # 束ねる：隣のスイングとの差 ×ATR
    w=0.5,      # 線（束の一番上）からの幅 ×ATR
    sp=5,       # 2つのスイングの最小の間隔（本）
    gmax=60,    # 最大の間隔（本）
    yL=1.45,    # 1つ目のスイング：手前12本に、線より yL×ATR 以上下の安値
    HL=5,       # 1つ目のスイング：線を終値で越えるのが HL 本目以降
    age=48,     # 最後のスイングからブレイクまでの最大の本数
    n=160,      # スイングを覚えておく最大の本数
    lock=12,    # 同じ向きのブレイクのあと、線の内側へ戻らない限り次を取らない本数
    gapA=0.15,  # 窓：ブレイク足の始値が線をこれ×ATR 超えていたら「窓」
)
EPS = 0.05
GAP_S = 6 * 3600       # 週明けの窓の足：前の足から6時間より後に始まる足


class _Sw:
    __slots__ = ("p", "v", "a", "body", "yl", "mx", "mn", "mx4", "r", "nxt")

    def __init__(self, p, v, a, body, yl, mx, mx4):
        self.p, self.v, self.a, self.body, self.yl, self.mx, self.mx4 = p, v, a, body, yl, mx, mx4
        self.mn, self.r, self.nxt = 1e18, None, p + 1


def _atr(H, L, C, n=14):
    """ATR(14)＝真の値幅の単純平均（TradingView の ta.sma(ta.tr(true), 14)）。最初の足の真の値幅は 高値−安値。"""
    tr = np.empty(len(C))
    tr[0] = H[0] - L[0]
    tr[1:] = np.maximum(H[1:] - L[1:], np.maximum(abs(H[1:] - C[:-1]), abs(L[1:] - C[:-1])))
    out = np.full(len(C), np.nan)
    cs = np.cumsum(tr)
    out[n - 1:] = (cs[n - 1:] - np.concatenate([[0.0], cs[:-n]])) / n
    return out


def _run(t, O, H, L, C, A, p, lines=None):
    """向きをそろえた（買いの形の）系列で、確定ブレイクの一覧を返す。各要素 (b, 線, 1つ目のスイング, 2つ目のスイング, 束の下端)。
    lines にリストを渡すと、各足 b で「足 b−1 までの値で成り立っている EQ の線」(b, 線, 束の下端, 1つ目, 2つ目) を足す
    （足 b の終値は問わない。ブレイクの判定の直前の状態。2026-12-06、RP-012 で追加。ブレイクの一覧は変わらない）。"""
    k = p["k"]
    G = np.zeros(len(C), bool)
    G[1:] = (t[1:] - t[:-1]) > GAP_S
    B = np.where(G, C, np.maximum(O, C))                    # 実体の上端（週明けの足は終値だけ）
    pend, act, out = [], [], []
    lb, ll = None, None
    for b in range(len(C)):
        # 1) スイングの候補（足 p＝b−k）
        pp = b - k
        if pp >= k + 1 and A[pp - 1] > 0:
            a_ = A[pp - 1]
            hp, bp = H[pp], B[pp]
            pkH = all(H[pp - j] <= hp and H[pp + j] <= hp for j in range(1, k + 1))
            pkB = all(B[pp - j] <= bp and B[pp + j] <= bp for j in range(1, k + 1))
            if pkH or pkB:
                i0 = pp if G[pp] else pp - 1
                i1 = pp + 1 if G[pp + 1] else pp + 2
                v = B[i0:i1].max()
                mnl = L[max(pp - p["ml"], 0):pp + 1].min()
                if hp - bp <= p["wm"] * a_ and v - bp <= p["os"] * a_ and mnl <= v - p["y"] * a_:
                    mn12 = L[max(pp - 12, 0):pp + 1].min()
                    mx = C[pp + 1:b].max() if k >= 2 else -1e18
                    seg4 = C[pp + 1:min(b, pp + p["HL"])]
                    mx4 = seg4.max() if (k >= 2 and len(seg4)) else -1e18
                    pend.append(_Sw(pp, v, a_, bp, (v - mn12) / a_, mx, mx4))
        # 2) 反発の確定待ち
        keep = []
        for s in pend:
            dead = False
            for q in range(s.nxt, b + 1):
                if q > s.p + p["m"]:
                    dead = True
                    break
                cq = C[q]
                if cq > s.v + EPS * s.a:
                    dead = True
                    break
                s.mn = min(s.mn, cq)
                if cq <= s.v - p["x"] * s.a or (q >= s.p + p["H"] - 1 and s.mn <= s.v - p["x2"] * s.a):
                    s.r = q
                    break
            s.nxt = b + 1
            if s.r is not None:
                act.append(s)
            elif not dead:
                keep.append(s)
        pend = keep
        # 3) 使えなくなったスイングを外し、ブレイクを判定
        Ab = A[b - 1] if b >= 1 else np.nan
        if not np.isnan(Ab):
            act = [s for s in act if not (s.r < b and (b - s.p > p["n"] or s.mx > s.v + 0.3 * max(Ab, s.a)))]
            if lines is not None:
                for top, bot, pa, pe in _pairs(act, b, C, Ab, None, p):
                    lines.append((b, top, bot, pa.p, pe.p))
            if b >= 1 and C[b] > C[b - 1]:
                best = None
                for r in _pairs(act, b, C, Ab, True, p):
                    if best is None or r[0] < best[0]:
                        best = r
                if best is not None:
                    locked = False
                    if p["lock"] > 0 and lb is not None and b - lb <= p["lock"]:
                        back = any(C[z] < ll for z in range(lb + 1, b))
                        locked = not back
                    if not locked:
                        lb, ll = b, best[0]
                        out.append((b, best[0], best[2].p, best[3].p, best[1]))
                        act = [s for s in act if s.p not in (best[2].p, best[3].p)]
        # 4) この足の終値を、各スイングのその後の最高の終値に入れる
        c0 = C[b]
        for s in act + pend:
            if b > s.p:
                s.mx = max(s.mx, c0)
                if b <= s.p + p["HL"] - 1:
                    s.mx4 = max(s.mx4, c0)
    return out


def _pairs(act, b, C, A, need_break, p):
    """Equal の候補（束ごと）。返り値 (線, 束の下端, 1つ目, 2つ目) の一覧。need_break のときは、足 b の終値で線を越えたものだけ。
    need_break が None のときは、足 b の終値を問わない（足 b−1 までで成り立っている線。active_lines 用）。"""
    live = sorted([s for s in act if s.r < b], key=lambda s: s.v)
    out = []
    nl = len(live)
    if nl < 2:
        return out
    c0, c1 = C[b], C[b - 1]
    st = 0
    for j in range(1, nl + 1):
        if j == nl or live[j].v - live[j - 1].v > p["g"] * A:
            if j - st >= 2:
                top = live[j - 1].v
                if need_break is None:
                    okb = True
                else:
                    okb = (c0 > top and c1 <= top + 0.3 * A) if need_break else c0 <= top + EPS * A
                if okb:
                    mem = [s for s in live[st:j] if top - s.v <= p["w"] * A]
                    bot = min([top] + [s.v for s in mem])
                    mem.sort(key=lambda s: s.p)
                    pa = pe = None
                    pg = None
                    for u, a in enumerate(mem):
                        if a.yl >= p["yL"] and a.mx4 <= a.v + EPS * a.a and a.mx <= top + EPS * A and u + 1 <= len(mem) - 1:
                            for e in mem[u + 1:]:
                                dp = e.p - a.p
                                if p["sp"] <= dp <= p["gmax"] and a.r <= e.p and b - e.p <= p["age"]:
                                    gap = abs(a.body - e.body)
                                    if pg is None or gap <= pg:
                                        pa, pe, pg = a, e, gap
                    if pa is not None:
                        out.append((top, bot, pa, pe))
            st = j
    return out


def detect(bars, p=P_REB6):
    """確定ブレイクの一覧（時刻順）。各要素 dict(b, dir, L, atr, gap, s1, s2, touches, span, first, last)。
    b：ブレイク足、L：線（実際の価格）、atr：ブレイク足の1本前の ATR(14)、gap：窓（始値が線を gapA×ATR 超えていた）、
    s1・s2：2つのスイングの足。eqlevel.detect の事象と同じ鍵も持たせる（touches＝2、span＝ブレイク足 − 1つ目のスイング）。"""
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    A = _atr(H, L, C)
    ev = []
    for d, name in ((1, "long"), (-1, "short")):
        o, h, l_, c = (O, H, L, C) if d == 1 else (-O, -L, -H, -C)
        for b, top, s1, s2, bot in _run(t, o, h, l_, c, A, p):
            Lv = d * top
            gap = bool(O[b] > Lv + p["gapA"] * A[b - 1]) if d == 1 else bool(O[b] < Lv - p["gapA"] * A[b - 1])
            ev.append(dict(b=b, dir=name, L=Lv, atr=float(A[b - 1]), gap=gap, s1=s1, s2=s2, bot=d * bot,
                           touches=2, span=b - s1, first=s1, last=s2))
    ev.sort(key=lambda e: (e["b"], e["dir"]))
    return ev, A


def active_lines(bars, p=P_REB6):
    """各足 b で、足 b−1 までの値で成り立っている R6 の EQ の線（ブレイクの判定の直前の状態。足 b の高値・安値・終値は使わない）。
    返り値：dict(b, dir, L, bot, s1, s2, atr) の一覧。dir＝"long" は Equal High（上に線）、"short" は Equal Low（下に線）。
    atr＝足 b の1本前の ATR(14)。detect と同じ処理の中で集めるので、detect の確定ブレイクの線は、その足の一覧に必ず入る。
    2026-12-06、RP-012（刈り取りからの反転）で追加。detect の結果は変わらない。"""
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    A = _atr(H, L, C)
    out = []
    for d, name in ((1, "long"), (-1, "short")):
        o, h, l_, c = (O, H, L, C) if d == 1 else (-O, -L, -H, -C)
        acc = []
        _run(t, o, h, l_, c, A, p, lines=acc)
        for b, top, bot, s1, s2 in acc:
            out.append(dict(b=b, dir=name, L=d * top, bot=d * bot, s1=s1, s2=s2, atr=float(A[b - 1])))
    out.sort(key=lambda e: (e["b"], e["dir"], e["L"]))
    return out
