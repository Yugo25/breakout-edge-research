"""AOI 第8.6版の候補（探索中・未固定、2026-11-11）：本人の v8.5 フィードバック（Notion「v8.5feedback」、10事例）を規則にしたもの。

検出（線・反応・独立した点・1h の確定ブレイク）は第8.4版の候補（v84.py の PARAMS_V84）のまま。ブレイクの判定も検出の線で行い、
ヒゲ先の線は表示（と記録）にだけ使う。第8.6版の候補の事象＝第8.4版の事象のうち、刈り取りなし・中抜けでないもの。事象ごとに次を付け、
5分足の執行モデル（本人が 2026-11-11 に書いた形）をシミュレーションする。仕様は docs/algorithms/aoi-v86.md。
買い（上抜け）で書き、売りは上下を反転して同じ処理を通す。A＝ブレイク足の1本前までの 1h足の ATR(14)。

1h の属性（annotate）
  tip      ：ヒゲ先の線。反応の足の高値（ヒゲ先）で検出の線から TIP_MAX×A 以内のもののうち、±TIP_W×A の中にいちばん多くのヒゲ先が集まる価格（同数なら、
             集まったヒゲ先との距離の合計が小さいもの、さらに同じなら価格に近い側）。2本以上集まらなければ、検出の線のまま。
             本人：「せっかく髭が揃っているのに…」（事例2・5・10）
  tip_brk  ：ブレイク足の終値が ヒゲ先の線 + BRK×A を越えているか（記録用。2026-11-11 に見送りの条件から外した：決定 No.31）
  sweep    ：ブレイク足の直前 SWEEP_N 本の中に、ヒゲが線を SWEEP_X×A 以上越えた足があるか（刈り取り）。
             本人：「長すぎる下髭。下に溜まってた注文がかられてしまっている」（事例10）
  blank_mid：中抜け。v85 の「離れて戻った型」（いちばん長い空白が形成の AWAY_FRAC 以上、その間に AWAY_DEP×A 以上離れる）で、
             戻ってからの最初の反応からブレイク足までが LATE_MIN 本未満。
             本人：「中間の時間帯に反応が全くない。最初の一個と、ブレイク前の反応だけ」（事例7）、
             「ブレイクの前に、きちんと独立して複数回反応しているのが良い」（事例1）

5分足の執行（exec_trade）
  待つ    ：1h のブレイク足が閉じてから WAIT 本（2時間）まで
  見送り  ：きっかけの前に、5分足の安値が 1h ブレイク足の安値を割った（ブレイク足の否定）／2時間でタイムアウト
  きっかけ：5分足の終値が、1h ブレイク足の高値を上回った最初の足。その終値で成行（買いは ask）
  SL      ：その抜けの起点＝1h ブレイク足の高値を付けた5分足の、次の足から、きっかけの足までの最安値（1h の高値から押して、
             そこから高値を抜けた動きの始まり）。入値からの距離が MIN_R×A 未満なら、SL を 1h ブレイク足の安値に置く
             （floor="bar_end"、2026-11-11 の本人の決定）。MIN_R＝0.6：本人の7件の SL は 0.6〜1.0×A。
             旧（floor="widen"）：入値 − MIN_R×A まで広げる（1h ブレイク足の安値より下にはしない）。
             旧（origin="max_before"、2026-11-11 の最初の版）：きっかけの前のいちばん高い高値のあとの最安値。確定後に 1h の高値を
             ヒゲで少し越えた足があると、その足が基準になり、起点がきっかけの直前の小さい押しになってしまった（本人の指摘：
             XAUUSD 2026-11-09 14:00 トロント、起点は 4125 の安値のはず）。
             比較用：sl_mode="pivot"（いちばん新しい5分足の谷のうち MIN_R×A 以上離れたもの。なければブレイク足の安値）
  TP      ：左に見えるいちばん近いスイング＝直近 TP_LOOK 本の5分足の山（左右 TP_PIV 本）のうち、入値 + TP_MIN×R 以上で
             いちばん近いもの。なければ（または TP_FAR×R より遠ければ）入値 + TP_DEFAULT×R
  決済    ：同じ5分足で SL と TP の両方なら SL。期限は確定から HORIZON_H 時間（最後の5分足の終値）
"""
import numpy as np

import v85

P86 = dict(tip_w=0.1, tip_max=0.25, sweep_n=6, sweep_x=1.0, late_min=6,
           wait=24, sl_mode="extreme", origin="hour_high", floor="bar_end", sl_piv=3, min_r=0.6, tp_piv=12, tp_look=1440, tp_min=1.0, tp_far=3.0, tp_default=2.0, horizon_h=24,
           tp_mode="swing", be=None, trigger="hb", retest=12)


def tip_line(tips, L, A, w, tmax):
    """ヒゲ先（反応の足の高値）がいちばん集まる価格。返り値：(価格, 集まった本数)。"""
    best = None
    tips = [u for u in tips if abs(u - L) <= tmax * A]
    for v in tips:
        m = [u for u in tips if abs(u - v) <= w * A]
        key = (len(m), -sum(abs(u - v) for u in m), -v)
        if best is None or key > best[0]:
            best = (key, v)
    if best is None or best[0][0] < 2:
        return L, 1
    return best[1], best[0][0]


def annotate(lg, bars, b, L, A, p84, p=P86):
    """lg：v84.Long84（向きをそろえた bars）。事象（ブレイク足 b・線 L）に第8.6版の属性を付ける。"""
    s = lg.line_state(b, L, A, set())
    c = bars[b]["c"]
    T, tn = tip_line([bars[q]["h"] for q in s["reacts"]], L, A, p["tip_w"], p["tip_max"])
    f = v85.form(bars, b, L, A, s["rebounds"], s["first"])
    ends = [g[-1] for g in s["rebounds"]]
    starts = [g[0] for g in s["rebounds"][1:]] + [b]
    gi = max(range(len(ends)), key=lambda i: (starts[i] - ends[i], max([L - bars[q]["l"] for q in range(ends[i] + 1, starts[i])] + [0.0]), i))
    late_span = b - starts[gi]
    sweep = max([(bars[q]["h"] - T) / A for q in range(max(s["first"], b - p["sweep_n"]), b)] + [0.0])
    return dict(tip=T, tip_n=tn, tip_shift=(T - L) / A, tip_brk=c > T + p84["brk"] * A,
                sweep_x=sweep, sweep=sweep >= p["sweep_x"],
                away=f["form"] == "away", gap_frac=f["gap_frac"], gap_dep=f["gap_dep"], late_span=late_span,
                late_reb=f["late_reb"], early_span=f["early_span"],
                blank_mid=f["form"] == "away" and late_span < p["late_min"])


def swing_highs(H, k):
    n = len(H)
    ok = np.ones(n, bool)
    ok[:k] = False
    ok[n - k:] = False
    for i in range(1, k + 1):
        ok[k:n - k] &= H[k:n - k] > H[k - i:n - k - i]
        ok[k:n - k] &= H[k:n - k] >= H[k + i:n - k + i]
    return ok


def exec_trade(t, X, piv, pivo, d, tb, Hb, Lb, A, spread, p=P86):
    """1件の事象の執行。t：5分足の時刻。X＝(H, L, O, C)（向きをそろえた5分足）。piv：5分足の山（TP 用）。pivo：5分足の谷（SL の起点用）。
    tb：1h ブレイク足の始まり。Hb・Lb：向きをそろえたブレイク足の高値・安値。返り値 dict（skip が空なら取引）。"""
    H, L_, O, C = X
    adj = spread if d == 1 else 0.0
    ex = 0.0 if d == 1 else -spread
    i0 = int(np.searchsorted(t, tb))
    j0 = int(np.searchsorted(t, tb + 3600))
    jw = int(np.searchsorted(t, tb + 3600 + p["wait"] * 300))
    iend = int(np.searchsorted(t, tb + 3600 * (p["horizon_h"] + 1)))
    if j0 >= iend - 1 or i0 >= j0:
        return None
    for j in range(j0, min(jw, iend - 1)):
        if L_[j] < Lb:
            return dict(skip="否定")
        if p["trigger"] != "now":
            hit = C[j] > Hb
        else:                                   # 比較用：確定の直後に成行
            hit = True
        if not hit:
            continue
        entry = C[j] + adj
        seg = H[i0:j0] if p["origin"] == "hour_high" else H[i0:j]
        pk = i0 + int(len(seg) - 1 - np.argmax(seg[::-1]))      # 1h ブレイク足の高値を付けた5分足（旧：きっかけの前の最高値）
        if p["trigger"] == "now":
            sl = Lb
        elif p["sl_mode"] == "extreme":         # 主の形：最高値を付けた足のあとの最安値
            sl = L_[pk + 1:j + 1].min()
        else:                                   # 比較用：いちばん新しい5分足の谷（左右 SL_PIV 本）のうち、入値から MIN_R×A 以上離れたもの
            sl = Lb
            for q in range(j - p["sl_piv"], i0 - 1, -1):
                if pivo[q] and L_[q] <= entry - p["min_r"] * A:
                    sl = max(Lb, L_[q])
                    break
        jt = j
        if p["trigger"] == "retest":            # 探索の変形：きっかけのあと、1h ブレイク足の高値まで戻るのを指値で待つ（RETEST 本まで）
            fill = None
            for q in range(j + 1, min(j + 1 + p["retest"], iend - 1)):
                if L_[q] + adj <= Hb:
                    fill = q
                    break
            if fill is None:
                return dict(skip="戻らず")
            entry, j = Hb, fill - 1             # 足 fill の中で約定。その足から SL を見る（TP は次の足から）
            sl = min(sl, L_[jt])
        R = entry - sl
        if R < p["min_r"] * A and p["trigger"] != "now":
            if p["floor"] == "bar_end":           # 起点が近すぎたら、SL を 1h ブレイク足の端に置く（2026-11-11、決定 No.34）
                sl = Lb
            else:                                 # 旧：入値 − MIN_R×A まで広げる（1h ブレイク足の端より先にはしない）
                sl = max(Lb, entry - p["min_r"] * A) if p["trigger"] == "hb" else entry - p["min_r"] * A
            R = entry - sl
        tp = entry + p["tp_default"] * R
        if p["tp_mode"] == "swing":
            lo_q = max(0, j - p["tp_look"])
            hi_q = j - p["tp_piv"]
            if hi_q > lo_q:
                lv = H[lo_q:hi_q][piv[lo_q:hi_q]]
                lv = lv[lv >= entry + p["tp_min"] * R]
                if len(lv) and lv.min() <= entry + p["tp_far"] * R:
                    tp = lv.min()
        else:
            tp = entry + float(p["tp_mode"]) * R
        cur_sl, res, out = sl, "期限", None
        mfe = 0.0
        for q in range(j + 1, iend):
            lo, hi = L_[q] + ex, H[q] + ex
            if lo <= cur_sl:
                out, res = (cur_sl if q == j + 1 and jt != j else min(cur_sl, O[q] + ex)), ("SL" if cur_sl == sl else "BE")
                break
            if hi >= tp and not (q == j + 1 and jt != j):
                out, res = tp, "TP"
                break
            mfe = max(mfe, (hi - entry) / R)
            if p["be"] is not None and mfe >= p["be"]:
                cur_sl = entry
        if out is None:
            out = C[iend - 1] + ex
        return dict(skip="", j=j, entry=entry, sl=sl, tp=tp, R=R, r_atr=R / A, rr=(tp - entry) / R,
                    net=(out - entry) / R, res=res, wait=(t[jt] + 300 - (tb + 3600)) / 60, spread_r=spread / R, mfe=mfe)
    return dict(skip="タイムアウト")
