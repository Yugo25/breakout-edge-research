"""5分足を執行足にする：1h足で決めた AOI の線とブレイクに、5分足でいつ・どう入るか（探索的な記述、探索期間のみ）。

AOI とブレイクを決めるのは 1h足（第8.4版の候補）。5分足は、入る時点・SL・TP の順序を正しく測るためだけに使う。
事象は2種類。
  A. 線に届いた足（level_test.py の tests.csv：AOI の線・C1 ただの高値・C2 任意の価格）。1h足の確定を待たない入り方
  B. 終値で確定したブレイク（第8.4版の事象）。比較の相手は「ただの高値のブレイク」＝直近12本の実体の高値を
     0.32×ATR 超えて終値で抜けた足のうち、第8.4版の事象でないもの（線は、その実体の高値）
買いの向きにそろえて書き、売りは上下を反転して同じ処理を通す。ATR は 1h足の ATR(14)（事象の足の1本前まで）。

約定の決まり（Dukascopy は bid。買いは ask＝bid + スプレッドで入り bid で出る。売りは bid で入り ask で出る）
  逆指値：ask（売りは bid）が価格に届いた5分足で約定。その足が価格を飛び越えて始まれば、始値で約定
  指値  ：ask（売りは bid）が価格まで下がった5分足で約定
  成行  ：5分足の終値で約定
  SL・TP：同じ5分足で両方に届いたら SL。逆指値・指値が約定した足では、SL は数え、TP は数えない（厳しい側）
  期限  ：事象の足のあと 24時間（1h足の検証と同じ観測期間）。届かなければ、最後の5分足の終値で決済
  リスク：エントリーから SL までが 0.1×ATR 未満の形は、取引しない（スプレッドに対して小さすぎる）

使い方: python3 studies/06-aoi-v8-detection/pipeline/exec_5m.py [XAUUSD|EURUSD]   （先に level_test.py と diagnose_v84.py を同じ銘柄で実行しておく）
出力:   studies/06-aoi-v8-detection/results/exec_5m{,_eurusd}/summary.out、touches.csv.gz、breaks.csv.gz、grid_touch.csv、grid_break.csv、path.csv
"""
import gzip
import json
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402  （sys.argv[1] の銘柄を読む）
import v84  # noqa: E402

ROOT = LT.ROOT
SYM = LT.SYM
SPREAD = LT.SPREAD
OUT = ROOT / f"studies/06-aoi-v8-detection/results/exec_5m{LT.TAG}"
OUT.mkdir(parents=True, exist_ok=True)
SEED = LT.SEED
HORIZON_H = 24
P = v84.PARAMS_V84
MIN_RISK = 0.1
PATH_MIN = (5, 10, 15, 30, 60, 120, 240, 480, 720, 1440)
HOLD_MIN = (15, 30, 60, 120, 240, 480, 1440)
KEY_TOUCH = 1        # A4・追加の集計で使う入り方：「5分足の終値が線の上」
SL_SET = [("line", 0.1), ("line", 0.25), ("line", 0.5), ("line", 1.0), ("ent", 0.25), ("ent", 0.5), ("ent", 1.0),
          ("sw", 0.0), ("bar", 0.0)]
TP_SET = [("r", 1.0), ("r", 1.5), ("r", 2.0), ("r", 3.0), ("atr", 0.5), ("atr", 1.0), ("atr", 2.0), ("time", 0.0)]
STRUCTS = [(s, t) for s in SL_SET for t in TP_SET]
SYMM = STRUCTS.index((("ent", 1.0), ("atr", 1.0)))        # 情報の物差し：エントリーから ±1ATR の枠
lines = []


def say(s=""):
    lines.append(s)
    print(s, flush=True)


def sname(st):
    (a, x), (b, y) = st
    sl = {"line": f"線−{x:g}ATR", "ent": f"入値−{x:g}ATR", "sw": "直近1時間の安値の外", "bar": "ブレイク足の外"}[a]
    tp = {"r": f"{y:g}R", "atr": f"+{y:g}ATR", "time": "24時間後の終値"}[b]
    return f"SL {sl}・TP {tp}"


# ───────────────────────── 5分足
class M5:
    def __init__(self, sym):
        b = json.loads(gzip.open(ROOT / f"data/ohlcv-5m-dukascopy/{sym}.json.gz").read())["bars"]
        self.t = np.array(b["t"])
        self.o, self.h, self.l, self.c = (np.array(b[k], float) for k in "ohlc")

    def al(self, d):
        """向き d にそろえた (高値, 安値, 始値, 終値)。"""
        if d == 1:
            return self.h, self.l, self.o, self.c
        return -self.l, -self.h, -self.o, -self.c


def first(mask):
    i = int(np.argmax(mask)) if len(mask) else 0
    return i if len(mask) and mask[i] else None


def evaluate(X, k, entry, kind, La, A, iend, spread, d_eff, bar_lo=None):
    """エントリー（足 k・価格 entry・種類 kind）に、SL×TP の全部の形を当てる。返り値：(Net R の配列, リスク ÷ ATR の配列)。

    X は向き d_eff にそろえた5分足。kind："mkt"（足 k の終値で成行）／"stop"／"limit"（足 k の中で約定）。
    """
    H, L_, O, C = X
    exit_adj = 0.0 if d_eff == 1 else -spread
    s = k + 1 if kind == "mkt" else k
    net = np.full(len(STRUCTS), np.nan)
    risk = np.full(len(STRUCTS), np.nan)
    if s >= iend:
        if kind != "mkt" or k >= iend:
            return net, risk
    lo = L_[s:iend] + exit_adj
    hi = H[s:iend] + exit_adj
    op = O[s:iend] + exit_adj
    n = len(lo)
    runmin = np.minimum.accumulate(lo) if n else lo
    hi_tp = hi.copy()
    if kind != "mkt" and n:
        hi_tp[0] = -np.inf
    runmax = np.maximum.accumulate(hi_tp) if n else hi_tp
    last = (C[iend - 1] if iend - 1 >= k else C[k]) + exit_adj
    sw = L_[max(0, k - 12):k + (1 if kind == "mkt" else 0)]
    sw_lo = (min(sw.min(), entry) if len(sw) else entry)
    for v, ((sa, sx), (ta, tx)) in enumerate(STRUCTS):
        if sa == "line":
            sl = La - sx * A
        elif sa == "ent":
            sl = entry - sx * A
        elif sa == "sw":
            sl = sw_lo - 0.05 * A
        else:
            if bar_lo is None:
                continue
            sl = bar_lo - 0.05 * A
        R = entry - sl
        if R < MIN_RISK * A:
            continue
        tp = entry + tx * R if ta == "r" else entry + tx * A if ta == "atr" else np.inf
        i_sl = int(np.searchsorted(-runmin, -sl, side="left")) if n else 0
        i_tp = int(np.searchsorted(runmax, tp, side="left")) if n and np.isfinite(tp) else n
        if i_sl < n and i_sl <= i_tp:
            ex = min(sl, op[i_sl]) if (i_sl > 0 or kind == "mkt") else sl      # 飛び越えて始まれば始値
        elif i_tp < n:
            ex = tp
        else:
            ex = last
        net[v] = (ex - entry) / R
        risk[v] = R / A
    return net, risk


# ───────────────────────── きっかけ（買いの向き。返り値：(足, 価格, 種類) または None）
def t_stop(X, i0, i1, price, adj):
    H, _, O, _ = X
    k = first(H[i0:i1] + adj >= price)
    return None if k is None else (i0 + k, max(price, O[i0 + k] + adj), "stop")


def t_limit(X, i0, i1, price, adj):
    _, L_, O, _ = X
    k = first(L_[i0:i1] + adj <= price)
    return None if k is None else (i0 + k, min(price, O[i0 + k] + adj), "limit")


def t_close_above(X, i0, i1, price, adj):
    _, _, _, C = X
    k = first(C[i0:i1] > price)
    return None if k is None else (i0 + k, C[i0 + k] + adj, "mkt")


def t_pullback_confirm(X, i0, i1, zone, floor, adj):
    """安値が zone 以下まで押したあと、前の5分足の高値を終値で超えた陽線。その前に floor を割ったら見送り。"""
    H, L_, O, C = X
    z = first(L_[i0:i1] <= zone)
    if z is None:
        return None
    z += i0
    for j in range(max(z, i0 + 1), i1):
        if L_[z:j + 1].min() <= floor:
            return None
        if C[j] > H[j - 1] and C[j] > O[j]:
            return (j, C[j] + adj, "mkt")
    return None


def t_dip_then_stop(X, i0, i1, zone, price, adj):
    """安値が zone 以下まで押したあと、price を上に抜けたら逆指値で入る（押してからの再開）。"""
    H, L_, O, _ = X
    z = first(L_[i0:i1] <= zone)
    if z is None or i0 + z + 1 >= i1:
        return None
    return t_stop(X, i0 + z + 1, i1, price, adj)


# ───────────────────────── A. 線に届いた足
TOUCH_TRIGS = ["線で逆指値", "5分足の終値が線の上", "5分足の終値が線+0.1ATR", "5分足の終値が線+0.32ATR",
               "線を抜けて15分後に成行", "線を抜けて30分後に成行", "抜けたあと線への戻りを指値", "抜けたあと線+0.2ATRへの戻りを指値",
               "抜けて線に戻り、再び上げた5分足", "1h足の終値（今の規則に近い）", "反応：5分足の終値が線−0.1ATR（逆向き）",
               "反応：最初の1時間の終値が線の手前（逆向き）"]


def touch_row(m5, r, spread):
    d, t0, A = int(r["d"]), int(r["t"]), float(r["atr"])
    La = float(r["L"])                       # tests.csv の線は、向きをそろえた値（売りは符号が反転している）
    X = m5.al(d)
    H, L_, O, C = X
    adj = spread if d == 1 else 0.0
    i0, i1 = np.searchsorted(m5.t, t0), np.searchsorted(m5.t, t0 + 3600)
    iend = int(np.searchsorted(m5.t, t0 + 3600 * (HORIZON_H + 1)))
    kk = first(H[i0:i1] >= La)
    if kk is None or i1 - i0 < 6:
        return None
    k = i0 + kk
    out = dict(minute=int((m5.t[k] - t0) // 60), gap_open=float(O[k] >= La), first5=(C[k] - La) / A,
               first5_rng=(H[k] - L_[k]) / A)
    for mn in PATH_MIN:
        q = min(iend - 1, int(np.searchsorted(m5.t, m5.t[k] + mn * 60)) - 1)
        out[f"pos_{mn}"] = float(np.clip((C[max(q, k)] - La) / A, -5, 5))      # 外れ値（窓開け）は ±5ATR で丸める
    # 線から ±1ATR（スプレッドなし）。届いた5分足の安値は、届く前かもしれないので数えない版と、数える版
    hi, lo = H[k + 1:iend], L_[k + 1:iend]
    a, b_ = first(hi >= La + A), first(lo <= La - A)
    if H[k] >= La + A:
        br = 1.0
    elif a is None and b_ is None:
        br = (C[iend - 1] - La) / A
    else:
        br = 1.0 if (b_ is None or (a is not None and a < b_)) else -1.0
    out["br5"] = br
    out["br5_pess"] = -1.0 if L_[k] <= La - A else br
    for w in (0.25, 0.5):
        a, b_ = first(hi >= La + w * A), first(lo <= La - w * A)
        out[f"br5_{w:g}"] = ((C[iend - 1] - La) / A if a is None and b_ is None
                             else w if (b_ is None or (a is not None and a < b_)) else -w)
    # 届く前の5分足の様子（先読みなし：足 k より前だけ）
    if k >= 40:
        out.update(rise_1h=(La - C[k - 12]) / A, rise_3h=(La - C[k - 36]) / A,
                   rng_1h=(H[k - 12:k].max() - L_[k - 12:k].min()) / A, rng_3h=(H[k - 36:k].max() - L_[k - 36:k].min()) / A,
                   near_3h=float((H[k - 36:k] >= La - 0.1 * A).sum()), vol5=float((H[k - 12:k] - L_[k - 12:k]).mean()) / A,
                   higher_low=(L_[k - 6:k].min() - L_[k - 12:k - 6].min()) / A,
                   up_bars_1h=float((C[k - 12:k] > O[k - 12:k]).mean()))
    w3 = min(iend, k + 36)
    trig = {}
    trig["線で逆指値"] = (k, max(La, O[k] + adj), "stop") if H[k] + adj >= La else t_stop(X, k, i1, La, adj)
    for nm, x in (("5分足の終値が線の上", 0.0), ("5分足の終値が線+0.1ATR", 0.1), ("5分足の終値が線+0.32ATR", 0.32)):
        trig[nm] = t_close_above(X, k, w3, La + x * A, adj)
    c0 = trig["5分足の終値が線の上"]
    for nm, n in (("線を抜けて15分後に成行", 3), ("線を抜けて30分後に成行", 6)):
        trig[nm] = (k + n, C[k + n] + adj, "mkt") if k + n < iend else None
    if c0 is not None:
        j = c0[0]
        out["e5_wait"] = (j - k) * 5.0                      # 線に届いてから、終値が線の上で確定するまで（分）
        out["e5_dist"] = (C[j] - La) / A
        for mn in HOLD_MIN:                                 # 5分足の終値で入り、mn 分後の終値で出る（スプレッドなし）
            q = min(iend - 1, int(np.searchsorted(m5.t, m5.t[j] + 300 + mn * 60)) - 1)
            out[f"e5_ret_{mn}"] = (C[max(q, j)] - C[j]) / A
        trig["抜けたあと線への戻りを指値"] = t_limit(X, j + 1, min(iend, j + 37), La, adj)
        trig["抜けたあと線+0.2ATRへの戻りを指値"] = t_limit(X, j + 1, min(iend, j + 37), La + 0.2 * A, adj)
        trig["抜けて線に戻り、再び上げた5分足"] = t_pullback_confirm(X, j + 1, min(iend, j + 37), La + 0.1 * A, La - 0.5 * A, adj)
    if r["brk"] == 1 and i1 < iend:
        trig["1h足の終値（今の規則に近い）"] = (i1 - 1, C[i1 - 1] + adj, "mkt")
    res = {}
    for nm in TOUCH_TRIGS[:10]:
        tg = trig.get(nm)
        res[nm] = evaluate(X, tg[0], tg[1], tg[2], La, A, iend, spread, d) if tg else None
        if tg and spread == 0:
            out[f"e_{TOUCH_TRIGS.index(nm)}"] = (tg[1] - La) / A
    # 逆向き（反応を取る）
    Xf = m5.al(-d)
    adjf = spread if -d == 1 else 0.0
    kf = first(C[k:min(i1 + 0, iend)] < La - 0.1 * A)
    tg = (k + kf, Xf[3][k + kf] + adjf, "mkt") if kf is not None else None
    res[TOUCH_TRIGS[10]] = evaluate(Xf, tg[0], tg[1], tg[2], -La, A, iend, spread, -d) if tg else None
    tg = (i1 - 1, Xf[3][i1 - 1] + adjf, "mkt") if (C[i1 - 1] < La and i1 < iend) else None
    res[TOUCH_TRIGS[11]] = evaluate(Xf, tg[0], tg[1], tg[2], -La, A, iend, spread, -d) if tg else None
    return out, res


# ───────────────────────── B. 終値で確定したブレイク
BREAK_TRIGS = ["終値で成行", "15分後に成行", "30分後に成行", "1時間後に成行", "2時間後に成行",
               "指値：終値−0.25ATR", "指値：終値−0.5ATR", "指値：終値−1ATR", "指値：終値と線の中間", "指値：線+0.1ATR", "指値：線",
               "指値：線−0.25ATR", "逆指値：ブレイク足の高値の上", "逆指値：終値+0.25ATR", "逆指値：終値+0.5ATR",
               "線の近くまで押して、上げた5分足", "中間まで押して、上げた5分足", "0.5ATR 押して、上げた5分足",
               "中間まで押してから、ブレイク足の高値の上", "線の近くまで押してから、終値の上",
               "失敗：5分足の終値が線−0.1ATR（逆向き）", "失敗：5分足の終値がブレイク足の安値の下（逆向き）",
               "伸びすぎ：終値+1ATR で逆向きの指値"]
WAIT_BARS = 72        # きっかけを待つのは、ブレイク足の終値から6時間（5分足72本）まで


def break_row(m5, tb, d, La, A, Cb, Hb, Lb, Ob, spread):
    """tb：ブレイク足の始まり（UNIX秒）。La・Cb・Hb・Lb・Ob は向きをそろえた線と、ブレイク足の終値・高値・安値・始値。"""
    X = m5.al(d)
    H, L_, O, C = X
    adj = spread if d == 1 else 0.0
    i0 = int(np.searchsorted(m5.t, tb))
    j0 = int(np.searchsorted(m5.t, tb + 3600))
    iend = int(np.searchsorted(m5.t, tb + 3600 * (HORIZON_H + 1)))
    if iend - j0 < 12:
        return None
    jw = min(iend, j0 + WAIT_BARS)
    out = dict(ext=(Cb - La) / A, bar_rng=(Hb - Lb) / A, up_wick=(Hb - Cb) / A, body=(Cb - Ob) / A)
    if j0 - i0 >= 10:                                        # ブレイク足の中の様子（終値の時点で分かること）
        h, l, c = H[i0:j0], L_[i0:j0], C[i0:j0]
        kx = first(h >= La)
        out.update(cross_min=float((m5.t[i0 + kx] - tb) // 60) if kx is not None else np.nan,
                   closes_above=float((c > La).mean()), last15=(c[-1] - c[-4]) / A, last30=(c[-1] - c[-7]) / A,
                   first30=(c[5] - Ob) / A, max_dd=float(np.max(np.maximum.accumulate(h) - l)) / A,
                   close_in_rng=(Cb - Lb) / (Hb - Lb) if Hb > Lb else np.nan,
                   vol5=float((h - l).mean()) / A,
                   dip_after_cross=(La - l[kx:].min()) / A if kx is not None else np.nan)
    if i0 >= 40:
        out.update(pre_rng_1h=(H[i0 - 12:i0].max() - L_[i0 - 12:i0].min()) / A,
                   pre_near_3h=float((H[i0 - 36:i0] >= La - 0.1 * A).sum()))
    # 終値のあとの5分足の道筋（スプレッドなし）
    for mn in PATH_MIN:
        q = min(iend - 1, int(np.searchsorted(m5.t, tb + 3600 + mn * 60)) - 1)
        out[f"pos_{mn}"] = float(np.clip((C[max(q, j0)] - Cb) / A, -5, 5)) if q >= j0 else np.nan
    seg_l = L_[j0:iend]
    out["dip_6h"] = (Cb - L_[j0:jw].min()) / A
    out["back_to_line_6h"] = float(L_[j0:jw].min() <= La)
    out["mae_24"] = (Cb - seg_l.min()) / A
    out["mfe_24"] = (H[j0:iend].max() - Cb) / A
    mid = (Cb + La) / 2
    trig = {"終値で成行": (j0 - 1, Cb + adj, "mkt")}
    for nm, n in (("15分後に成行", 3), ("30分後に成行", 6), ("1時間後に成行", 12), ("2時間後に成行", 24)):
        q = j0 - 1 + n
        trig[nm] = (q, C[q] + adj, "mkt") if q < iend - 1 else None
    for nm, p_ in (("指値：終値−0.25ATR", Cb - 0.25 * A), ("指値：終値−0.5ATR", Cb - 0.5 * A), ("指値：終値−1ATR", Cb - A),
                   ("指値：終値と線の中間", mid), ("指値：線+0.1ATR", La + 0.1 * A), ("指値：線", La), ("指値：線−0.25ATR", La - 0.25 * A)):
        trig[nm] = t_limit(X, j0, jw, p_, adj)
    for nm, p_ in (("逆指値：ブレイク足の高値の上", Hb + 0.02 * A), ("逆指値：終値+0.25ATR", Cb + 0.25 * A),
                   ("逆指値：終値+0.5ATR", Cb + 0.5 * A)):
        trig[nm] = t_stop(X, j0, jw, p_, adj)
    trig["線の近くまで押して、上げた5分足"] = t_pullback_confirm(X, j0, jw, La + 0.2 * A, La - 0.5 * A, adj)
    trig["中間まで押して、上げた5分足"] = t_pullback_confirm(X, j0, jw, mid, La - 0.5 * A, adj)
    trig["0.5ATR 押して、上げた5分足"] = t_pullback_confirm(X, j0, jw, Cb - 0.5 * A, La - 0.5 * A, adj)
    trig["中間まで押してから、ブレイク足の高値の上"] = t_dip_then_stop(X, j0, jw, mid, Hb + 0.02 * A, adj)
    trig["線の近くまで押してから、終値の上"] = t_dip_then_stop(X, j0, jw, La + 0.2 * A, Cb, adj)
    res = {}
    for nm in BREAK_TRIGS[:20]:
        tg = trig.get(nm)
        res[nm] = evaluate(X, tg[0], tg[1], tg[2], La, A, iend, spread, d, bar_lo=Lb) if tg else None
        if tg and spread == 0:
            out[f"e_{BREAK_TRIGS.index(nm)}"] = (tg[1] - Cb) / A
            out[f"w_{BREAK_TRIGS.index(nm)}"] = (tg[0] - (j0 - 1)) * 5.0
    # 逆向き
    Xf = m5.al(-d)
    adjf = spread if -d == 1 else 0.0
    kf = first(C[j0:jw] < La - 0.1 * A)
    tg = (j0 + kf, Xf[3][j0 + kf] + adjf, "mkt") if kf is not None else None
    res[BREAK_TRIGS[20]] = evaluate(Xf, tg[0], tg[1], tg[2], -La, A, iend, spread, -d, bar_lo=-Hb) if tg else None
    kf = first(C[j0:jw] < Lb)
    tg = (j0 + kf, Xf[3][j0 + kf] + adjf, "mkt") if kf is not None else None
    res[BREAK_TRIGS[21]] = evaluate(Xf, tg[0], tg[1], tg[2], -La, A, iend, spread, -d, bar_lo=-Hb) if tg else None
    tg = t_limit(Xf, j0, jw, -(Cb + A), adjf)
    res[BREAK_TRIGS[22]] = evaluate(Xf, tg[0], tg[1], tg[2], -La, A, iend, spread, -d, bar_lo=-Hb) if tg else None
    return out, res


# ───────────────────────── 集計
def ci(x, g, rng, b=1000):
    x = np.asarray(x, float)
    ok = ~np.isnan(x)
    if ok.sum() < 20:
        return np.nan, np.nan
    return tuple(LT.boot_ci(x[ok], np.asarray(g)[ok], rng, b=b))


def dci(x, gx, y, gy, rng, b=1000):
    x, y = np.asarray(x, float), np.asarray(y, float)
    a, c = ~np.isnan(x), ~np.isnan(y)
    if a.sum() < 20 or c.sum() < 20:
        return np.nan, np.nan
    return tuple(LT.boot_diff(x[a], np.asarray(gx)[a], y[c], np.asarray(gy)[c], rng, b=b))


def fmt(m, lo, hi):
    return f"{m:+.3f}（{lo:+.3f}〜{hi:+.3f}）"


def bh(p):
    p = np.asarray(p, float)
    o = np.argsort(p)
    q = np.empty(len(p))
    prev = 1.0
    for rank, i in zip(range(len(p), 0, -1), o[::-1]):
        prev = min(prev, p[i] * len(p) / rank)
        q[i] = prev
    return q


def feature_scan(D, feats, y, rng, label):
    rows = []
    for f in feats:
        x = D[[f, y, "year", "date"]].dropna()
        if len(x) < 200 or x[f].nunique() < 4:
            continue
        rho, p = stats.spearmanr(x[f], x[y])
        qs = x[f].quantile([1 / 3, 2 / 3]).to_numpy()
        lo3, hi3 = x[x[f] <= qs[0]], x[x[f] > qs[1]]
        dlo, dhi = dci(hi3[y], hi3["date"], lo3[y], lo3["date"], rng, b=500)
        yrs = [np.sign(g.loc[g[f] > qs[1], y].mean() - g.loc[g[f] <= qs[0], y].mean()) for _, g in x.groupby("year")
               if (g[f] > qs[1]).sum() >= 5 and (g[f] <= qs[0]).sum() >= 5]
        diff = hi3[y].mean() - lo3[y].mean()
        rows.append(dict(set=label, feature=f, n=len(x), rho=rho, p=p, low=lo3[y].mean(), high=hi3[y].mean(), diff=diff,
                         lo=dlo, hi=dhi, years=f"{sum(s == np.sign(diff) for s in yrs)}/{len(yrs)}"))
    F = pd.DataFrame(rows)
    if len(F):
        F["q"] = bh(F["p"])
    return F


def grid_table(NET, RISK, meta, trigs, rng, half):
    """NET[spread][きっかけ]：事象×形の Net R。meta：事象ごとの date・year。half：前半（発見用）の真偽。"""
    rows = []
    for ti, nm in enumerate(trigs):
        for v, st in enumerate(STRUCTS):
            x0, x1, rk = NET[0][:, ti, v], NET[1][:, ti, v], RISK[:, ti, v]
            ok = ~np.isnan(x1)
            if ok.sum() < 100:
                continue
            lo, hi = ci(x1, meta["date"], rng, b=300)
            yr = pd.Series(x1[ok]).groupby(meta["year"].to_numpy()[ok]).mean()
            rows.append(dict(trigger=nm, struct=sname(st), n=int(ok.sum()), fill=ok.mean(), win=float((x1[ok] > 0).mean()),
                             net0=np.nanmean(x0), net=np.nanmean(x1), lo=lo, hi=hi, risk_atr=np.nanmean(rk),
                             net_first=np.nanmean(x1[half]), net_second=np.nanmean(x1[~half]),
                             years_pos=f"{int((yr > 0).sum())}/{len(yr)}", total=np.nansum(x1)))
    return pd.DataFrame(rows)


def run_set(m5, rows, fn, trigs):
    """rows の各事象を spread 0 と SPREAD で計算。返り値：(事象の表, NET[2][事象, きっかけ, 形], RISK)。"""
    recs, nets, risks = [], [[], []], []
    for r in rows:
        o0 = fn(m5, r, 0.0)
        if o0 is None:
            continue
        o1 = fn(m5, r, SPREAD)
        recs.append(dict(r, **o0[0]))
        for si, o in enumerate((o0, o1)):
            nets[si].append([o[1][nm][0] if o[1].get(nm) is not None else np.full(len(STRUCTS), np.nan) for nm in trigs])
        risks.append([o1[1][nm][1] if o1[1].get(nm) is not None else np.full(len(STRUCTS), np.nan) for nm in trigs])
    return pd.DataFrame(recs), [np.array(nets[0]), np.array(nets[1])], np.array(risks)


def trig_summary(title, sets, trigs, rng, base):
    """きっかけごと：約定した割合、エントリーから ±1ATR の枠（スプレッドなし＝情報、あり＝実際）、比較の相手との差。"""
    say(title)
    (nA, DA, NA), others = sets[0], sets[1:]
    for ti, nm in enumerate(trigs):
        x0, x1 = NA[0][:, ti, SYMM], NA[1][:, ti, SYMM]
        ok = ~np.isnan(x0)
        if ok.sum() < 30:
            say(f"- {nm}: {int(ok.sum())}件（少ないので省く）")
            continue
        lo, hi = ci(x0, DA["date"], rng)
        lo1, hi1 = ci(x1, DA["date"], rng)
        s = f"- {nm}: 約定 {ok.mean():.0%}（{int(ok.sum())}件）  枠 {fmt(np.nanmean(x0), lo, hi)}  コスト込み {fmt(np.nanmean(x1), lo1, hi1)}"
        for nB, DB, NB in others:
            y0 = NB[0][:, ti, SYMM]
            if (~np.isnan(y0)).sum() >= 30:
                dlo, dhi = dci(x0, DA["date"], y0, DB["date"], rng)
                s += f"  ｜{nB} {np.nanmean(y0):+.3f}（約定 {(~np.isnan(y0)).mean():.0%}）、差 {fmt(np.nanmean(x0) - np.nanmean(y0), dlo, dhi)}"
        say(s)
    if base is not None:
        say(base)


def main():
    rng = np.random.default_rng(SEED)
    rnd = random.Random(SEED)
    m5 = M5(SYM)
    unit = 1e4 if SYM == "EURUSD" else 1.0
    say(f"# 5分足を執行足にした検証（{SYM}、Dukascopy bid、探索期間のみ、AOI は第8.4版の候補）")
    say(f"5分足 {len(m5.t):,}本。スプレッド {SPREAD * unit:g}{'pips' if SYM == 'EURUSD' else 'ドル'}（固定の仮定）。ATR は 1h足の ATR(14)。"
        f"区間は日単位のブートストラップ 95%。形の数：SL {len(SL_SET)}通り × TP {len(TP_SET)}通り ＝ {len(STRUCTS)}。")

    # ══════════ A. 線に届いた足
    T = pd.read_csv(ROOT / f"studies/06-aoi-v8-detection/results/level_test{LT.TAG}/tests.csv")
    sets = []
    for g in ("AOI", "C1 ただの高値", "C2 任意の価格"):
        D, N, R = run_set(m5, T[T.grp == g].to_dict("records"), touch_row, TOUCH_TRIGS)
        D["e5_br0"], D["e5_br1"] = N[0][:, KEY_TOUCH, SYMM], N[1][:, KEY_TOUCH, SYMM]
        D["stop_br0"] = N[0][:, 0, SYMM]
        sets.append((g, D, N, R))
    (_, DA, NA, RA), (_, D1, N1, R1), (_, D2, N2, R2) = sets
    pd.concat([DA, D1, D2]).to_csv(OUT / "touches.csv.gz", index=False, float_format="%.6g")

    say()
    say("## A. 線に届いた足（1h足の確定を待たない）")
    say("### A1. 線から ±1ATR：5分足の正しい順序で（スプレッドなし）")
    for g, D, _, _ in sets:
        lo, hi = ci(D["br5"], D["date"], rng, b=2000)
        lo1, hi1 = ci(D["br"], D["date"], rng, b=2000)
        net = D["br5"] - SPREAD / D["atr"]
        lon, hin = ci(net, D["date"], rng, b=2000)
        say(f"- {g}: {len(D):,}件  5分足 {fmt(D.br5.mean(), lo, hi)}  1h足の近似 {fmt(D.br.mean(), lo1, hi1)}  "
            f"届いた5分足の安値も数える厳しい版 {D.br5_pess.mean():+.3f}  スプレッドを引くと {fmt(net.mean(), lon, hin)}")
    for g, D, _, _ in sets[1:]:
        lo, hi = dci(DA["br5"], DA["date"], D["br5"], D["date"], rng, b=2000)
        say(f"- AOI − {g}: {fmt(DA.br5.mean() - D.br5.mean(), lo, hi)}")
    say("- 枠の幅を変える（AOI／C1／C2）: " + "  ".join(
        f"±{w}ATR {DA[c].mean():+.3f}／{D1[c].mean():+.3f}／{D2[c].mean():+.3f}" for w, c in (("0.25", "br5_0.25"), ("0.5", "br5_0.5"), ("1", "br5"))))
    say("- AOI 年ごと（5分足）: " + "  ".join(f"{y} {x.br5.mean():+.2f}" for y, x in DA.groupby("year")))
    say("- AOI 向き: " + "  ".join(f"{'買い' if d == 1 else '売り'} {x.br5.mean():+.3f}（{len(x)}）" for d, x in DA.groupby("d")))

    say("### A2. 偏りはいつ生まれるか：線に届いたあとの位置（終値 − 線、ATR 単位。線で約定したとして）")
    prow = []
    for g, D, _, _ in sets:
        say(f"- {g}: " + "  ".join(f"{mn}分 {D[f'pos_{mn}'].mean():+.3f}" for mn in PATH_MIN))
        for mn in PATH_MIN:
            lo, hi = ci(D[f"pos_{mn}"], D["date"], rng, b=500)
            prow.append(dict(set="touch", grp=g, minute=mn, mean=D[f"pos_{mn}"].mean(), lo=lo, hi=hi, n=len(D)))
    lo, hi = ci(DA["first5"], DA["date"], rng)
    say(f"- AOI：届いた5分足の終値の位置 {fmt(DA.first5.mean(), lo, hi)}。届いた5分足が線を飛び越えて始まった割合 {DA.gap_open.mean():.1%}。"
        f"1h足の中で届いた分（中央値）{DA.minute.median():.0f}分")
    for a, b_ in ((5, 60), (60, 240), (240, 1440)):
        x = DA[f"pos_{b_}"] - DA[f"pos_{a}"]
        y = D2[f"pos_{b_}"] - D2[f"pos_{a}"]
        lo, hi = ci(x, DA["date"], rng)
        dlo, dhi = dci(x, DA["date"], y, D2["date"], rng)
        say(f"- AOI：{a}分 → {b_}分の間に進んだ幅 {fmt(x.mean(), lo, hi)}  C2 との差 {fmt(x.mean() - y.mean(), dlo, dhi)}")

    trig_summary("### A3. 5分足での入り方ごと（エントリーから ±1ATR の枠。スプレッドなし＝情報の量／コスト込み。比較は同じ入り方の C1・C2）",
                 [x[:3] for x in sets], TOUCH_TRIGS, rng, None)

    say("### A4. 線の性質と、届く前の5分足の様子で、成果は変わるか（AOI。「5分足の終値が線の上」で入り、そこから ±1ATR の枠との順位相関。下位3分の1 → 上位3分の1）")
    feats = ["minute", "rise_1h", "rise_3h", "rng_1h", "rng_3h", "near_3h", "vol5", "higher_low", "up_bars_1h", "first5", "first5_rng",
             "e5_wait", "e5_dist", "gap_m", "points", "rebounds", "formation", "since_last", "dep_last", "amp", "pokes"]
    DA["hour"] = pd.to_datetime(DA["t"], unit="s", utc=True).dt.hour
    FA = feature_scan(DA, feats, "e5_br0", rng, "AOI")
    F2 = feature_scan(D2.assign(hour=0), [f for f in feats if f in D2 and D2[f].notna().sum() > 200], "e5_br0", rng, "C2")
    for _, f in FA.sort_values("p").iterrows():
        c2 = F2[F2.feature == f.feature]
        say(f"- {f.feature}: ρ {f.rho:+.3f}（p {f.p:.3f}、補正後 q {f.q:.2f}）  {f.low:+.3f} → {f.high:+.3f}  差 {fmt(f['diff'], f.lo, f.hi)}  年 {f.years}"
            + (f"  ｜C2 では差 {c2['diff'].iloc[0]:+.3f}" if len(c2) else ""))
    pd.concat([FA, F2]).to_csv(OUT / "feature_scan_touch.csv", index=False, float_format="%.5g")
    say("- 時刻（UTC、4時間ごと。同じ枠／件数）: " + "  ".join(
        f"{h}〜{h + 3}時 {x.e5_br0.mean():+.3f}（{int(x.e5_br0.notna().sum())}）" for h, x in DA.groupby(DA.hour // 4 * 4)))
    say("- 届いた分（1h足の中）: " + "  ".join(f"{a}〜{a + 14}分 {x.e5_br0.mean():+.3f}（{int(x.e5_br0.notna().sum())}）" for a, x in DA.groupby(DA.minute // 15 * 15)))
    say("### A4'. 「5分足の終値が線の上」で入り、時間で出る（スプレッドなしの平均、ATR 単位。かっこ内は C1／C2）")
    say("- " + "  ".join(f"{mn}分後 {DA[f'e5_ret_{mn}'].clip(-5, 5).mean():+.3f}（{D1[f'e5_ret_{mn}'].clip(-5, 5).mean():+.3f}／{D2[f'e5_ret_{mn}'].clip(-5, 5).mean():+.3f}）" for mn in HOLD_MIN))
    cost = (SPREAD / DA["atr"])
    say(f"- スプレッド ÷ ATR：平均 {cost.mean():.3f}、中央値 {cost.median():.3f}。年ごと: " + "  ".join(f"{y} {(SPREAD / x['atr']).mean():.3f}" for y, x in DA.groupby("year")))
    say("- 年ごとの枠（スプレッドなし → コスト込み）: " + "  ".join(f"{y} {x.e5_br0.mean():+.2f}→{x.e5_br1.mean():+.2f}" for y, x in DA.groupby("year")))

    say("### A5. SL・TP の形（AOI、コスト込みの Net R。前半＝2015〜2019年、後半＝2020年〜。形は全部で "
        f"{len(TOUCH_TRIGS)}×{len(STRUCTS)} 通り）")
    half = (DA["year"] <= 2019).to_numpy()
    GA = grid_table(NA, RA, DA, TOUCH_TRIGS, rng, half)
    half2 = (D2["year"] <= 2019).to_numpy()
    G2 = grid_table(N2, R2, D2, TOUCH_TRIGS, rng, half2)
    GA = GA.merge(G2[["trigger", "struct", "net", "net0"]].rename(columns={"net": "net_c2", "net0": "net0_c2"}), on=["trigger", "struct"], how="left")
    GA.to_csv(OUT / "grid_touch.csv", index=False, float_format="%.5g")
    report_grid(GA, "C2")

    # ══════════ B. 終値で確定したブレイク
    from breakout.data import atr_series, load_bars
    from breakout.splits import split_of
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{SYM}.json")
    atr = atr_series(bars, 14)
    ev = json.loads((ROOT / f"work/aoi_v8/v84_events_{SYM.lower()}.json").read_text())
    split = [split_of(bars, i, HORIZON_H) for i in range(len(bars))]
    t1 = np.array([x["t"] for x in bars])
    dt1 = pd.to_datetime(t1, unit="s", utc=True)

    def brow(b, d, L, A, extra):
        x = bars[b]
        hb, lb = (x["h"], x["l"]) if d == 1 else (-x["l"], -x["h"])
        return dict(b=b, d=d, t=int(t1[b]), atr=A, La=d * L, Cb=d * x["c"], Hb=hb, Lb=lb, Ob=d * x["o"],
                    date=dt1[b].strftime("%Y-%m-%d"), year=int(dt1[b].year), hour=int(dt1[b].hour), **extra)

    erows = [brow(e["b"], 1 if e["dir"] == "long" else -1, e["L"], e["atr"],
                  dict(points=e["points"], formation=e["formation"], rebounds=len(e["tips"]), pokes=len(e["pokes"])))
             for e in ev if split[e["b"]] == "explore"]
    evset = {(e["b"], 1 if e["dir"] == "long" else -1) for e in ev}
    crow = []
    O1 = np.array([x["o"] for x in bars])
    C1_ = np.array([x["c"] for x in bars])
    for d in (1, -1):
        BH = pd.Series(np.maximum(d * O1, d * C1_))
        M = BH.rolling(P["form_min"]).max().shift(1).to_numpy()
        for b in range(300, len(bars) - HORIZON_H):
            A = atr[b - 1]
            if split[b] == "explore" and A and d * C1_[b] > M[b] + P["brk"] * A and (b, d) not in evset:
                crow.append(brow(b, d, d * M[b], A, {}))
    rnd.shuffle(crow)
    crow = sorted(crow[:5 * len(erows)], key=lambda r: r["b"])

    def bfn(m5_, r, sp):
        return break_row(m5_, r["t"], r["d"], r["La"], r["atr"], r["Cb"], r["Hb"], r["Lb"], r["Ob"], sp)

    DE, NE, RE = run_set(m5, erows, bfn, BREAK_TRIGS)
    DC, NC, RC = run_set(m5, crow, bfn, BREAK_TRIGS)
    DE["grp"], DC["grp"] = "事象", "ただの高値のブレイク"
    pd.concat([DE, DC]).to_csv(OUT / "breaks.csv.gz", index=False, float_format="%.6g")

    say()
    say("## B. 終値で確定したブレイク（1h足でブレイクを確かめてから、5分足で入る）")
    say(f"第8.4版の事象 {len(DE):,}件（買い {int((DE.d == 1).sum())}・売り {int((DE.d == -1).sum())}）。比較の相手「ただの高値のブレイク」"
        f"{len(DC):,}件（直近{P['form_min']}本の実体の高値を {P['brk']}ATR 超えて終値で抜けた足で、事象でないもの。線はその高値）。"
        f"きっかけを待つのは終値から6時間まで。")
    say("### B1. 終値のあとの5分足の道筋（終値からの位置、ATR 単位、スプレッドなし）")
    for g, D in (("事象", DE), ("ただの高値のブレイク", DC)):
        say(f"- {g}: " + "  ".join(f"{mn}分 {D[f'pos_{mn}'].mean():+.3f}" for mn in PATH_MIN))
        for mn in PATH_MIN:
            lo, hi = ci(D[f"pos_{mn}"], D["date"], rng, b=500)
            prow.append(dict(set="break", grp=g, minute=mn, mean=D[f"pos_{mn}"].mean(), lo=lo, hi=hi, n=len(D)))
    pd.DataFrame(prow).to_csv(OUT / "path.csv", index=False, float_format="%.5g")
    say(f"- 事象：終値は線から平均 {DE.ext.mean():.2f}ATR 先。6時間以内の押しの深さ（終値から）中央値 {DE.dip_6h.median():.2f}ATR、"
        f"6時間以内に線まで戻る {DE.back_to_line_6h.mean():.1%}（比較 {DC.back_to_line_6h.mean():.1%}）。"
        f"24時間の最大の逆行 中央値 {DE.mae_24.median():.2f}ATR・最大の順行 中央値 {DE.mfe_24.median():.2f}ATR")
    say("- 押しの深さの分布（6時間以内、終値から。事象）: " + "  ".join(
        f"{x:g}ATR 以上 {(DE.dip_6h >= x).mean():.0%}" for x in (0.1, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0)))

    trig_summary("### B2. 5分足での入り方ごと（エントリーから ±1ATR の枠。スプレッドなし＝情報の量／コスト込み。比較は同じ入り方のただの高値のブレイク）",
                 [("事象", DE, NE), ("比較", DC, NC)], BREAK_TRIGS, rng, None)
    say("### B2'. 指値に届かなかった事象（置いていかれた取引）を、終値で入っていた場合の枠（スプレッドなし）")
    base = NE[0][:, 0, SYMM]
    for nm in ("指値：終値−0.25ATR", "指値：終値−0.5ATR", "指値：終値と線の中間", "指値：線"):
        ti = BREAK_TRIGS.index(nm)
        miss = np.isnan(NE[0][:, ti, SYMM])
        say(f"- {nm}: 届かなかった {miss.mean():.0%}（{int(miss.sum())}件）の終値からの枠 {np.nanmean(base[miss]):+.3f}、届いた事象の終値からの枠 {np.nanmean(base[~miss]):+.3f}")

    say("### B3. ブレイク足の中の5分足の様子で、成果は変わるか（事象。終値から ±1ATR の枠との順位相関）")
    DE["br_close"] = NE[0][:, 0, SYMM]
    DC["br_close"] = NC[0][:, 0, SYMM]
    bfe = ["ext", "bar_rng", "up_wick", "body", "cross_min", "closes_above", "last15", "last30", "first30", "max_dd", "close_in_rng",
           "vol5", "dip_after_cross", "pre_rng_1h", "pre_near_3h", "points", "formation", "rebounds", "pokes", "hour"]
    FE = feature_scan(DE, bfe, "br_close", rng, "事象")
    FC = feature_scan(DC, [f for f in bfe if f in DC and DC[f].notna().sum() > 200], "br_close", rng, "比較")
    for _, f in FE.sort_values("p").iterrows():
        c = FC[FC.feature == f.feature]
        say(f"- {f.feature}: ρ {f.rho:+.3f}（p {f.p:.3f}、補正後 q {f.q:.2f}）  {f.low:+.3f} → {f.high:+.3f}  差 {fmt(f['diff'], f.lo, f.hi)}  年 {f.years}"
            + (f"  ｜比較では差 {c['diff'].iloc[0]:+.3f}（q {c['q'].iloc[0]:.2f}）" if len(c) else ""))
    pd.concat([FE, FC]).to_csv(OUT / "feature_scan_break.csv", index=False, float_format="%.5g")
    say("- 時刻（UTC、4時間ごと。終値からの枠／件数）: " + "  ".join(
        f"{h}〜{h + 3}時 {x.br_close.mean():+.3f}（{len(x)}）" for h, x in DE.groupby(DE.hour // 4 * 4)))

    say(f"### B4. SL・TP の形（事象、コスト込みの Net R。前半＝2015〜2019年、後半＝2020年〜。形は全部で {len(BREAK_TRIGS)}×{len(STRUCTS)} 通り）")
    GE = grid_table(NE, RE, DE, BREAK_TRIGS, rng, (DE["year"] <= 2019).to_numpy())
    GC = grid_table(NC, RC, DC, BREAK_TRIGS, rng, (DC["year"] <= 2019).to_numpy())
    GE = GE.merge(GC[["trigger", "struct", "net", "net0"]].rename(columns={"net": "net_c2", "net0": "net0_c2"}), on=["trigger", "struct"], how="left")
    GE.to_csv(OUT / "grid_break.csv", index=False, float_format="%.5g")
    report_grid(GE, "比較")
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


def report_grid(G, cname):
    n = len(G)
    pos = (G.net > 0).mean()
    sig = int((G.lo > 0).sum())
    say(f"- 件数が100以上の形 {n}通り。コスト込みの Net R が正 {pos:.0%}、区間の下限が0より上 {sig}通り"
        f"（偶然だけでも {n}通りの 2.5%＝{n * 0.025:.0f}通りほどは出る）。スプレッドなしで正 {(G.net0 > 0).mean():.0%}")
    rho = stats.spearmanr(G.net_first, G.net_second)[0]
    say(f"- 前半と後半で、形の順位はどれだけ保たれるか：順位相関 {rho:+.2f}。前半の上位20通りの、後半の Net R の平均 "
        f"{G.nlargest(20, 'net_first').net_second.mean():+.3f}（全部の形の後半の平均 {G.net_second.mean():+.3f}）")
    say("- きっかけごと（その中の形の平均／最も良い形）:")
    for nm, x in G.groupby("trigger", sort=False):
        b = x.loc[x.net.idxmax()]
        say(f"    - {nm}: 平均 {x.net.mean():+.3f}（{cname} {x.net_c2.mean():+.3f}）  最良 {b.struct} {fmt(b.net, b.lo, b.hi)} "
            f"{int(b.n)}件・勝率 {b.win:.0%}・前半 {b.net_first:+.3f}／後半 {b.net_second:+.3f}・正の年 {b.years_pos}・{cname} {b.net_c2:+.3f}")
    say("- SL ごとの平均: " + "  ".join(f"{k.split('・')[0][3:]} {v:+.3f}" for k, v in
                                  G.assign(sl=G.struct.str.split("・").str[0]).groupby("sl", sort=False).net.mean().items()))
    say("- TP ごとの平均: " + "  ".join(f"{k} {v:+.3f}" for k, v in
                                  G.assign(tp=G.struct.str.split("・TP ").str[1]).groupby("tp", sort=False).net.mean().items()))
    say("- 上位10通り（コスト込み）:")
    for _, b in G.nlargest(10, "net").iterrows():
        say(f"    - {b.trigger}｜{b.struct}: {fmt(b.net, b.lo, b.hi)} {int(b.n)}件・約定 {b.fill:.0%}・勝率 {b.win:.0%}・リスク {b.risk_atr:.2f}ATR・"
            f"前半 {b.net_first:+.3f}／後半 {b.net_second:+.3f}・正の年 {b.years_pos}・{cname} {b.net_c2:+.3f}")


if __name__ == "__main__":
    main()
