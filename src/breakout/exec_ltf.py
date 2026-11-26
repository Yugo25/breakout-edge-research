"""手法 v1 の執行（下位足）。仕様は docs/algorithms/eq-break-method-v1.md §4〜§7。

1h の EQ 水準の確定ブレイク（eqlevel.detect）のあと、下位足（本来は1分足）の Equal Highs を終値で抜けた足で入り、
SL を直近の押し安値の外（近すぎれば水準の外）、TP を直近の 1h の水準（山と、過去の EQ 水準）の手前に置く。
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
    look_min=90,        # 構造を探す範囲（確定の何分前から）
    form_min=30,        # 構造の水準は、終値で抜かれてからこの時間は経っていること（範囲の始まりから抜かれていなければよい）。第1.5版で 15→30（本人の決定）
    skip_gap=True,      # 1h のブレイク足が窓を開けて水準を越えていたら見送る
    sw_min=2,           # 下位足の谷：左右それぞれ何分（sl_origin="leg" のときだけ使う。構造の水準は山かどうかを問わない）
    sep_min=3,          # Equal Highs の最初と最後のタッチ（と、そろった2つの高値）の最小の間隔（分）。第1.6版で 2→3（本人の決定）
    eq_depth=0.15,      # Equal Highs の中の押しの最小の深さ ×A
    eq_tol=0.10,        # Equal Highs の帯の幅 ×A（水準の下、この幅に届いた足をタッチとする。スプレッドより小さければスプレッド）
    sl_origin="structure",    # SL の起点：structure＝直近の押し安値（最後のタッチのまとまりの前）から／first＝構造の1つ目の足から／leg＝その前の谷から
    buf=1.0,            # SL・TP の余白（スプレッドの何倍）
    rmin_c=4.0,         # SL の最小の幅：スプレッドの何倍
    rmin_a=0.0,         # SL の最小の幅：×A
    rr_min=1.0,         # RR の下限
    tp_mode="nearest",  # nearest：直近の 1h 水準だけ（RR 不足なら見送り）／next：RR が足りる最初の水準まで先へ
    rr_far=3.5,         # 直近の 1h の水準までの RR がこれを超えたら、水準は遠すぎるとみて既定の倍率にする
    rr_default=2.0,     # 上に 1h の水準がないときの TP（×R）
    lvl_k=3, lvl_n=360,  # TP 用の 1h 水準：山の左右の本数、さかのぼる本数
    tp_eq=True,         # TP の候補に、過去に検出した 1h の EQ 水準（抜けたあとの線も）を加える
    be=0.8,             # 建値に移す含み益（×R）。None で使わない
    horizon_h=24,       # 最長の保有
    htf_sec=3600,       # 上位足（ブレイクを判定する足）の長さ（秒）。t0＝ブレイク足の始まり＋これ。4h 足の試行では 14400（2026-11-25）
    ny_block=(12, 17),  # 見送る確定時刻（NY の時、[開始, 終了)）。None で使わない
    tp_near_a=0.0,      # （試して採らなかった）TP の上限にする 1h の山は、入値からこの幅×A より先のものだけ。0.15 は XAUUSD 05-27 21:00 の「左のヒゲで RR 不足」を消した
    tp_near_struct=True,  # TP の上限にする 1h の山は、いま抜けた1分足の構造の帯（線 + 帯の幅）より先のものだけ。同じ高さの山は、いま抜けている帯の一部とみる。第1.7版。False で第1.6版と同じ
    retest_tol=0.15,    # 確定のあと、下位足が 1h の水準の帯（L ± この幅×A）に戻ったら、それより後にも触れられている構造だけを使う。None で使わない（第1.4版）
    # --- 1分足の執行 v2 の候補（2026-11-22。docs/algorithms/exec-1m-v2.md）。struct="v2" のときだけ使う。a＝下位足の ATR(14)
    struct="v17",       # v17：eq_structure（第1.3〜1.7版）／v2：eq_structure_v2／v21：eq_structure_v21
    v2_pre=30,          # M1 線を探す範囲（確定の何分前から）
    v2_tol=0.6,         # M2 タッチの帯 ×a
    v2_bounce=1.0,      # M3 反発の大きさ ×a
    v2_span=3,          # M3 最初と最後のタッチの間隔（分）
    v2_piv=1,           # M3 反発の山：左右の本数
    v2_post=True,       # M4 確定のあとに、反発してもう一度触れていること
    v2_burst=5.0,       # X8 きっかけの足の幅が ×a を超えたら見送り。None で使わない
    v2_sl_piv=2,        # S SL の起点：きっかけの直前の、左右この本数の谷
    v2_sl_buf=0.3,      # S SL の余白 ×a（スプレッドに足す）
    v2_sl_from="pivot",  # S SL の起点：pivot＝きっかけの直前の谷（左右 v2_sl_piv 本）／range＝1分足の線の最初の反応からきっかけの足までの最安値（2026-11-25 本人の案、試行）
    v21_body=True,      # v21：実体の端の並びも線の候補にし、ヒゲ先より多くの足がそろう高さを選ぶ（本人：XAUUSD 11-17）
    v21_body_win=2.0,   # v21：実体の線を探す幅（ヒゲ先の線から ×a 以内）。XAUUSD 11-17 は 1.43a
    # --- eq17（2026-11-24、本人の案）：1分足に 1h と同じ v1.7 の EQ 検出（eqlevel.break_at）を当て、確定から window_min 分以内に
    #     1分足の EQ の確定ブレイクが起きた足で入る。ATR・本数は1分足のもの。SL・急変・RR は v2.1 と同じ（v2_sl_piv・v2_sl_buf・v2_burst）
    eq17=None,          # eqlevel.P_EQ を上書きする値（dict）。None ならそのまま
    r6m=None,           # r6m（2026-11-24、本人の案）：1分足に R6 v1.1 の 1h 検出（eqrebound、rebound-v6）を当て、確定から window_min 分以内に
                        #   同じ向きの1分足の R6 の確定ブレイクが起きた足で入る。値は eqrebound.P_REB6 を上書き（dict）。SL・急変・RR は v2.1 と同じ
    r6m_warm=200,       # r6m：確定の何本前から1分足に当てるか（スイングを覚えるのは160本まで。状態をそろえるため）
    sl_min=None,        # SL の最低幅（銘柄 → 価格の幅の dict。run.py が sl_min_abs に入れる）。2026-11-24 本人：XAUUSD 8ドル（1pip＝1ドル）・EURUSD 4pips
    sl_min_abs=None,    # この事象の SL の最低幅（価格）。構造から決めた SL がこれより狭ければ、入値からこの幅に広げて入る（見送らない）。None で使わない
    tp_cap=None,        # TP の上限 ×R。決めた TP がこれより遠ければ 入値＋この倍率×R にする（R6 v1.1 の既定 3。2026-11-24）。None で使わない
)


def orient(o, h, l, c, d):
    """向きをそろえる（売りは上下反転）。返り値 (O, H, L, C)。"""
    if d == 1:
        return o, h, l, c
    return -o, -l, -h, -c


def ny_hour(t):
    return dt.datetime.fromtimestamp(int(t), NY).hour


def eq_structure(H, Bt, Lw, C, lo, j, sep, bw, depth, form, floor=-np.inf, fresh=-1):
    """足 j の時点（j−1 までの足）で見える、下位足の Equal Highs。範囲は lo 以降。第1.3版。
    返り値 (水準, 最初のタッチの足, SL の起点の足) か None。

    候補 L    ：範囲の中の足の高値で、floor より上、直前の終値以上のもの（山かどうかは問わない）。
    形成      ：範囲の中で、終値が L + depth を超えた最後の足の次から。形成が form 本より短い水準は使わない
                （終値で抜かれてから間もない水準＝レンジの途中の小さな棚は、構えるべき水準ではない）。
                終値が L を少し（depth 以内）越えただけの足は、形成を切らない。
    タッチ    ：形成の中で、高値か実体の上端が帯（L − bw 〜 L）にある足。実体が帯で止まっていれば、ヒゲは L を越えてよい。
    条件      ：タッチが2本以上で、最初と最後のタッチが sep 本以上離れ、その間に安値が L − depth 以下の押しがある
                （一度止められ、押し返されてから、もう一度届いている）。
                さらに、高値が L − bw/2 〜 L にある足が2本以上、sep 本以上離れてあること
                （その高さに、実際に高値が2つそろっている。1本だけ飛び出たヒゲの先には引かない）。
    再テストのあと：その高さの高値（帯の上半分の足）が、足 fresh（確定のあとに 1h の水準の帯へ戻った最後の足）以降に1本もない水準は使わない（第1.4版）。
                価格が 1h の水準まで戻ったあとは、それより前に触れられたきりの構造は、もう構えるべき水準ではない
                （本人の指摘：EURUSD 05-22 06:00。再テストのあとにできた 1.1603 の Equal Lows で入るのがよい）。
    選び方    ：条件を満たすうち、いちばん高い水準（レンジの端。途中の棚ではなく、何度も止められた端で構える）。
    SL の起点 ：最後のタッチのまとまり（間に、高値が帯に届かない足をはさまないタッチの並び）の、1つ前のまとまりの最後の足。
                そこから後の最安値が「直近の押し安値」になる。まとまりが1つなら、最初のタッチの足。"""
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
        eqh = np.nonzero((h >= L - bw / 2) & (h <= L))[0]      # L とほぼ同じ高さの高値（帯の上半分）
        if len(eqh) < 2 or eqh[-1] - eqh[0] < sep:
            continue
        if start + eqh[-1] < fresh:                            # その高さの高値が、再テストのあとに一度もない（第1.4版）
            continue
        clear = np.nonzero(h < zone)[0]
        clear = clear[clear < tq[-1]]
        org = tq[0]
        if len(clear) and clear[-1] > tq[0]:                 # 最後のまとまりの前の、空いた足の並び。その手前のタッチが起点
            prev = tq[tq < clear[-1]]
            org = prev[-1]
        return L, int(start + tq[0]), int(start + org)
    return None


def atr_ltf(H, L_, C, j, n=14):
    """足 j の手前 n 本の下位足の ATR（j を含まない）。"""
    q = np.arange(max(1, j - n), j)
    tr = np.maximum(H[q] - L_[q], np.maximum(np.abs(H[q] - C[q - 1]), np.abs(L_[q] - C[q - 1])))
    return float(tr.mean())


def eq_structure_v2(H, L_, j0, j, lo, a, tol, bounce, span, piv, post=True):
    """足 j の時点（j−1 までの足）で見える、下位足の Equal Highs（v2 の候補。docs/algorithms/exec-1m-v2.md）。
    返り値 (水準, 最初のタッチの足) か None。

    M1 線     ：lo（確定の v2_pre 分前）から j−1 までの最高値 x（いまのレンジの端）。
    M2 タッチ ：高値が x − tol 以上の足。
    M3 反発   ：タッチのうち、左右 piv 本の山（同値可）を反発の候補とし、山と山の間で安値が x − bounce 以下まで
                押していれば別の反発。反発が2回以上、最初と最後のタッチが span 本以上離れること。1回だけの高値には引かない。
    M4 再テスト：確定（j0）のあとに、安値が x − bounce 以下まで押した足があり、その後にもう一度タッチがあること。"""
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


def eq_structure_v21(H, Bt, L_, C, j0, j, lo, a, tol, bounce, span, piv, post=False, body=True, body_win=2.0):
    """v2.1（2026-11-22、本人の答えを反映。docs/algorithms/exec-1m-v2.md）。返り値 (水準, 最初のタッチの足) か None。

    v2 との違い：
      - 線はレンジの端に限らない。範囲（lo〜j−1）の高値と実体の上端を、高いほうから線の候補として試し、
        Equal Highs（反発2回以上）になる最初の高さを採る。1回だけ飛び出た高値（突っ込み）は飛ばす。
        形成は、その高さを終値で上に抜いた最後の足の次から（すでに抜かれた線は使わない）。
      - 実体の並び：ヒゲ先の線から body_win×a 以内の実体の上端の線のうち、そろう足がヒゲ先の線より多いものがあれば、
        いちばん多いものを採る（body=True）。
      - M4（確定後の再テスト）は既定で問わない（本人：確定前にできた綺麗な線を確定後に抜けたら入る）。"""
    if j < j0 or j - lo < 3:      # 確定直後の足（j0）から見る。確定前にできた線を、確定直後の足で抜けてもよい（決定 X2-4）
        return None
    cand = sorted({float(v) for v in H[lo:j]} | ({float(v) for v in Bt[lo:j]} if body else set()), reverse=True)

    def check(x, use_body):
        over = np.nonzero(C[lo:j] > x)[0]
        st = lo + int(over[-1]) + 1 if len(over) else lo
        ref = Bt if use_body else H
        tq = np.nonzero(ref[st:j] >= x - tol)[0] + st
        tq = tq[ref[tq] <= x + 1e-12] if use_body else tq
        if len(tq) < 2 or tq[-1] - tq[0] < span:
            return None
        vis, prev = 0, None
        for i in tq:
            if i - piv < 0 or i + piv >= j:
                continue
            if ref[i] < ref[i - piv:i].max() or ref[i] < ref[i + 1:i + piv + 1].max():
                continue
            if prev is None or L_[prev + 1:i].min(initial=np.inf) <= x - bounce:
                vis += 1
            prev = i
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
        if body:                                         # 同じまとまりの、実体の上端の線（ヒゲ先から body_win×a 以内）
            for xb in sorted({float(v) for v in Bt[lo:j]}, reverse=True):   # 実体の上端の値だけ
                if x - body_win * a < xb < x:
                    rb = check(xb, True)
                    if rb is not None and rb[0] > best[1][0]:
                        best = (xb, rb)
        return best[0], best[1][1]
    return None


def leg_origin(L_, b1, j, k, lo):
    """構造の1つ目の足 b1 より前（b1 を含む）の、いちばん新しい確定した谷（左右 k 本。右の k 本が j−1 までにそろう）。
    Equal Highs を作った上げの「起点」。lo までさかのぼって無ければ b1。"""
    for q in range(b1, max(lo, k) - 1, -1):
        if q + k <= j - 1 and L_[q] <= L_[q - k:q].min() and L_[q] <= L_[q + 1:q + k + 1].min():
            return q
    return b1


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


def levels_eq(events, c1, b, d, n):
    """TP 用の水準：過去に検出した 1h の EQ 水準（向きは問わない。抜けたあとの線も、支持・抵抗として使う）。第1.3版。
    events：eqlevel.detect の一覧（実際の価格）。c1：1h の終値（実際の価格）。b：いまのブレイク足。d：+1 買い・−1 売り。
    ブレイク足が b より前で n 本以内、かつ、その水準のブレイクより後の 1h の終値が、TP の側（買いなら上）へ越えていないもの。
    返り値：向きをそろえた値（買いはそのまま、売りは符号を反転）の昇順の配列。"""
    out = []
    for e in events:
        if not (b - n <= e["b"] < b):
            continue
        seg = c1[e["b"] + 1:b + 1]
        if not ((seg > e["L"]).any() if d == 1 else (seg < e["L"]).any()):
            out.append(d * float(e["L"]))
    return np.array(sorted(set(out)))


def tp_levels(o1, h1, l1, c1, events, b, d, p=None):
    """TP の候補（向きをそろえた値の昇順）を (1h の山, 過去の EQ 水準) の組で返す。simulate の lv にそのまま渡す。
    1h の山（levels_1h）は、近くにあれば RR 不足の理由になる。EQ 水準（levels_eq）は、RR が下限以上になるものだけを TP の候補にし、
    入値のすぐ先にある線（もう線の高さに来ている）は、障害とみなさない。"""
    p = p or P_EXEC
    oo, hh, _, cc = orient(o1, h1, l1, c1, d)
    a = levels_1h(hh, np.maximum(oo, cc), cc, b, p["lvl_k"], p["lvl_n"])
    return a, (levels_eq(events, c1, b, d, p["lvl_n"]) if p["tp_eq"] else np.array([]))


def simulate(t, O, H, L_, C, bar_min, e, lv, spread, d, p=P_EXEC):
    """1件の事象の執行。t・O・H・L_・C：向きをそろえた下位足。e：tb（ブレイク足の始まり）・L（水準）・A・Lb（ブレイク足の安値）。
    lv：levels_1h の配列。d：+1 買い・−1 売り。返り値 dict（skip が空なら取引）。"""
    nb = lambda m: max(1, math.ceil(m / bar_min))           # noqa: E731
    t0 = e["tb"] + p.get("htf_sec", 3600)
    if p["skip_gap"] and e.get("gap"):
        return dict(skip="窓")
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
    Bt = np.maximum(O, C)
    k, sep = nb(p["sw_min"]), nb(p["sep_min"])
    tol = max(spread, p["eq_tol"] * A)
    buf = p["buf"] * spread
    rmin = max(p["rmin_c"] * spread, p["rmin_a"] * A)
    seen = False
    if p.get("struct") == "eq17":                            # 1分足の v1.7 の EQ 検出の準備（範囲：確定の n+k+20 本前から待つ時間の終わりまで）
        from .eqlevel import P_EQ, _pivots, break_at
        q_eq = dict(P_EQ, **(p.get("eq17") or {}))
        s0, s1 = max(0, j0 - q_eq["n"] - q_eq["k"] - 20), min(jw, iend - 1)
        Hs, Bs, Cs, Os = H[s0:s1], Bt[s0:s1], C[s0:s1], O[s0:s1]
        sp = [(x, _pivots(x, q_eq["k"])) for x in {"wick": [Hs], "body": [Bs], "both": [Hs, Bs]}[q_eq["line"]]]
    if p.get("struct") == "r6m":                             # 1分足の R6 の検出：確定の r6m_warm 本前から、待つ時間の終わりまで1本ずつ進める
        from .eqrebound import P_REB6, _atr, _run
        q_r6 = dict(P_REB6, **(p.get("r6m") or {}))
        s0, s1 = max(0, j0 - p["r6m_warm"]), min(jw, iend - 1)
        A1 = _atr(H[s0:s1], L_[s0:s1], C[s0:s1])
        brk = {b_ + s0: (top, f1 + s0) for b_, top, f1, _f2, _bot in _run(t[s0:s1], O[s0:s1], H[s0:s1], L_[s0:s1], C[s0:s1], A1, q_r6)}
    rt = -1                                                  # 確定のあとで、1h の水準の帯に戻った最後の足（再テスト）
    for j in range(j0, min(jw, iend - 1)):
        if L_[j] < e["Lb"]:
            return dict(skip="否定")
        if p.get("retest_tol") is not None and j > j0 and L_[j - 1] <= Lv + p["retest_tol"] * A:
            rt = j - 1
        if p.get("struct") == "r6m":
            a = atr_ltf(H, L_, C, j)
            e1 = brk.get(j)
            eq = None if e1 is None else (e1[0], e1[1], e1[1])  # 線、1つ目のスイング（SL の谷を探す範囲の始まり）
            tol = max(spread, 0.15 * a)                         # TP の下限（いま抜けた帯）に使う幅。eq17 と同じ 0.15a
        elif p.get("struct") == "eq17":
            a = atr_ltf(H, L_, C, j)                          # 1分足の ATR（j の1本前まで。eqlevel の atr[b−1] と同じ）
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

        def target(R):
            """TP と種類。直近の 1h の水準の手前。水準がない・遠すぎる（RR が rr_far 超）ときは 既定の倍率。
            EQ 水準は、RR が下限以上になるものだけを数える（入値のすぐ先の線は飛ばす）。"""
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
            m = p["v2_sl_piv"]                                # きっかけの直前の、いちばん新しい谷（左右 m 本）
            org = None
            if p.get("v2_sl_from", "pivot") == "range":       # 1分足の線の最初の反応から、きっかけの足までの最安値（線からいちばん離れた点。2026-11-25 本人の案）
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
            p0 = leg_origin(L_, b1, j, k, lo)                  # 構造の前の谷。その足を含める
            s_org = L_[p0:j + 1].min() - buf
        else:
            p0 = (b1 if p["sl_origin"] == "first" else b2) + 1   # タッチの足の次から（タッチの足そのものは、上げてきた足のことがある）
            s_org = L_[p0:j + 1].min() - buf                   # 起点：直近の押し安値の外
        pk = i0 + int(np.argmax(H[i0:j0]))
        s_lvl = min(Lv, L_[pk:j + 1].min()) - buf              # 水準の外：1h の水準（と、ブレイク足の高値以降の安値）の外
        smin = max(p["sl_min_abs"], rmin) if p.get("sl_min_abs") else None
        if smin is not None:                                   # 最低幅：構造の SL が狭ければ、入値から最低幅まで広げる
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
