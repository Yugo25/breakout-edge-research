"""手法 v1 の執行（下位足）。仕様は docs/method/1h-eq-break-method.md §4〜§7。

1h の EQ 水準の確定ブレイク（eqlevel.detect）のあと、下位足（本来は1分足）の Equal Highs を終値で抜けた足で入り、
SL を構造の起点（近すぎれば水準の外）、TP を直近の 1h の水準の手前に置く。
買いで書き、売りは足を上下反転して同じ処理を通す（orient）。時間の長さは分で持ち、足の長さ（bar_min）で本数に直すので、
1分足でも5分足でも同じ関数で動く。A＝1h の ATR(14)（ブレイク足の1本前）、L＝EQ 水準、t0＝ブレイク足の確定時刻。
"""
import datetime as dt
import math
from zoneinfo import ZoneInfo

import numpy as np

NY = ZoneInfo("America/New_York")

P_EXEC = dict(
    window_min=30,      # きっかけを待つ時間（確定から）
    look_min=60,        # 構造を探す範囲（確定の何分前から）
    sw_min=2,           # 下位足の山：左右それぞれ何分
    sep_min=3,          # Equal Highs の2つの山の最小の間隔
    eq_tol=0.05,        # Equal Highs の「そろう」幅 ×A（スプレッドより小さければスプレッド）
    buf=1.0,            # SL・TP の余白（スプレッドの何倍）
    rmin_c=4.0,         # SL の最小の幅：スプレッドの何倍
    rmin_a=0.0,         # SL の最小の幅：×A
    rr_min=1.0,         # RR の下限
    tp_mode="nearest",  # nearest：直近の 1h 水準だけ（RR 不足なら見送り）／next：RR が足りる最初の水準まで先へ
    rr_default=2.0,     # 上に 1h の水準がないときの TP（×R）
    lvl_k=3, lvl_n=360,  # TP 用の 1h 水準：山の左右の本数、さかのぼる本数
    be=0.8,             # 建値に移す含み益（×R）。None で使わない
    horizon_h=24,       # 最長の保有
    ny_block=(12, 17),  # 見送る確定時刻（NY の時、[開始, 終了)）。None で使わない
)


def orient(o, h, l, c, d):
    """向きをそろえる（売りは上下反転）。返り値 (O, H, L, C)。"""
    if d == 1:
        return o, h, l, c
    return -o, -l, -h, -c


def ny_hour(t):
    return dt.datetime.fromtimestamp(int(t), NY).hour


def swing_confirmed(H, q, k, upto):
    """足 q が山か（左右 k 本のどれ以上でもある）。右の k 本が upto（その足を含む）までにそろっていること。"""
    if q - k < 0 or q + k > upto:
        return False
    return H[q] >= H[q - k:q].max() and H[q] >= H[q + 1:q + k + 1].max()


def equal_highs(H, C, lo, j, k, sep, tol):
    """足 j の時点（j−1 までの足）で見える、いちばん新しい Equal Highs。範囲は lo 以降。
    返り値 (水準, 1つ目の山, 2つ目の山) か None。条件：2つの山の高値の差 ≤ tol、間隔 ≥ sep、1つ目の山から j−1 まで終値が水準以下。"""
    sw = [q for q in range(max(lo, k), j - k) if swing_confirmed(H, q, k, j - 1)]
    for b2 in reversed(sw):
        for b1 in reversed(sw):
            if b1 > b2 - sep:
                continue
            if abs(H[b1] - H[b2]) > tol:
                continue
            lvl = max(H[b1], H[b2])
            if (C[b1:j] > lvl).any():
                continue
            return lvl, b1, b2
    return None


def levels_1h(H1, Bt1, C1, b, k, n):
    """TP 用の 1h の水準（買い側＝上にあるもの）。ブレイク足 b の前までで確定した高値の山・実体上端の山のうち、
    その後の終値で越えられていないもの。返り値：値の昇順の配列。"""
    out = []
    for x in (H1, Bt1):
        for q in range(max(k, b - n), b - k):
            if x[q] >= x[q - k:q].max() and x[q] >= x[q + 1:q + k + 1].max():
                if not (C1[q + 1:b + 1] > x[q]).any():
                    out.append(float(x[q]))
    return np.array(sorted(set(out)))


def simulate(t, O, H, L_, C, bar_min, e, lv, spread, d, p=P_EXEC):
    """1件の事象の執行。t・O・H・L_・C：向きをそろえた下位足。e：tb（ブレイク足の始まり）・L（水準）・A・Lb（ブレイク足の安値）。
    lv：levels_1h の配列。d：+1 買い・−1 売り。返り値 dict（skip が空なら取引）。"""
    nb = lambda m: max(1, math.ceil(m / bar_min))           # noqa: E731
    t0 = e["tb"] + 3600
    if p["ny_block"] and p["ny_block"][0] <= ny_hour(t0) < p["ny_block"][1]:
        return dict(skip="時間帯")
    adj = spread if d == 1 else 0.0                          # 買いは ask で入る
    ex = 0.0 if d == 1 else -spread                          # 売りは ask で決済を判定（反転した座標では −spread）
    i0 = int(np.searchsorted(t, e["tb"]))
    j0 = int(np.searchsorted(t, t0))
    jw = int(np.searchsorted(t, t0 + p["window_min"] * 60))
    iend = int(np.searchsorted(t, t0 + p["horizon_h"] * 3600))
    lo = int(np.searchsorted(t, t0 - p["look_min"] * 60))
    if j0 >= iend - 1 or i0 >= j0:
        return None
    A, Lv = e["A"], e["L"]
    k, sep = nb(p["sw_min"]), nb(p["sep_min"])
    tol = max(spread, p["eq_tol"] * A)
    buf = p["buf"] * spread
    rmin = max(p["rmin_c"] * spread, p["rmin_a"] * A)
    seen = False
    for j in range(j0, min(jw, iend - 1)):
        if L_[j] < e["Lb"]:
            return dict(skip="否定")
        eq = equal_highs(H, C, lo, j, k, sep, tol)
        if eq is None or eq[0] <= Lv:
            continue
        seen = True
        lvl, b1, b2 = eq
        if C[j] <= lvl:
            continue
        entry = C[j] + adj
        s1 = L_[b1:j + 1].min() - buf
        sl, sl_type = s1, "起点"
        if entry - sl < rmin:
            pk = i0 + int(np.argmax(H[i0:j0]))
            sl, sl_type = min(Lv, L_[pk:j + 1].min()) - buf, "水準の外"
            if entry - sl < rmin:
                return dict(skip="SL近すぎ", wait=(t[j] + bar_min * 60 - t0) / 60)
        R = entry - sl
        up = lv[lv > entry]
        tp = None
        if len(up) == 0:
            tp, tp_type = entry + p["rr_default"] * R, "既定"
        elif p["tp_mode"] == "nearest":
            tp, tp_type = up[0] - buf, "直近"
        else:
            for n_, v in enumerate(up):
                if (v - buf - entry) / R >= p["rr_min"]:
                    tp, tp_type = v - buf, "直近" if n_ == 0 else "先"
                    break
            if tp is None:
                tp, tp_type = up[-1] - buf, "先"
        rr = (tp - entry) / R
        base = dict(wait=(t[j] + bar_min * 60 - t0) / 60, entry=entry, sl=sl, tp=tp, R=R, rr=rr, sl_type=sl_type, tp_type=tp_type,
                    r_atr=R / A, spread_r=spread / R, eq=lvl, rr_near=(up[0] - buf - entry) / R if len(up) else float("nan"))
        if rr < p["rr_min"]:
            return dict(skip="RR不足", **base)
        cur, res, out, mfe = sl, "期限", None, 0.0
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
