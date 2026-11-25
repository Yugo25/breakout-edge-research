"""1h の Equal Highs/Lows（EQ 水準）の検出と、その確定ブレイク。手法 v1 の 1h 側（docs/algorithms/eq-break-method-v1.md §3）。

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

P_EQ = dict(line="both", k=5, n=160, tol=0.15, sep=2, dep=0.2, recent=50, cluster=3, cluster_span=4, cross=True)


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


def visits(H, Bt, C, start, b, L, tol, dep, O=None):
    """水準 L への「訪問」を数える（買いの形）。start〜b−1 の足を古い順に見る。
    返り値：確定した訪問の (最初のタッチの足, 最後のタッチの足, タッチの足の数, うち高値でのタッチの数) の一覧。

    タッチの足  ：高値が帯（L−tol 〜 L+tol）にある足（ヒゲで止められた）か、実体の上端が帯にある足（実体で止められた）。
                  実体が帯で止まっていれば、ヒゲが帯を越えていてもよい。
    離れた足    ：終値が L−dep 以下の足（その1時間は、水準から離れて終わった）。
    空いた足    ：高値が帯に届かない足（高値 < L−tol）。その1時間は、水準に一度も触れていない。
    訪問の始まり：タッチの足。その前に、離れた足が要る（下から上がってきたこと）。2回目からは、前のタッチのあとに空いた足も要る。
                  となり合う足・間の足も水準に触れている足が続くだけなら、1回の訪問（第1.3版。本人の指摘：隣り合う足がそろうだけでは EQ としない）。
    訪問の確定  ：訪問が始まった足より後の足が、離れた足になる（水準に届いたあと、1h の大きさで押し返された）。
    離れる足が来ないままブレイク足に届いた訪問（＝通過しただけの足）は数えない。
    反応の足が1本もない訪問も数えない（第1.4版）。反応の足＝タッチの足のうち、「1本前の足も帯に触れていて、それより高値が低い足」
    でないもの。帯に触れたまま高値を切り下げて離れていく足（下げの途中のヒゲ先）は、そこへ上がって押し返された反応ではない
    （本人の指摘：EURUSD 05-22 12:00 の 1.16068。1つ目の反応の足は高値を作っていない）。
    横切ってきた動き（第1.6版。O を渡したときだけ）：形成の最初の足の始値が帯の上（ブレイク側）にあれば、その足から始まる動きは
    上から水準を割ってきたもの。次のどちらかが起きるまで、その中の足は「離れた足」に数えない（下から上がってきた証拠にしない）。
      (a) 空いた足が出る（帯から一度離れた）
      (b) 1本前の足が離れた足の形（終値 ≤ L−dep）で、この足の高値が帯の下端以上かつ1本前の高値以上（下から高値を切り上げて戻ってきた）。
          この足から、訪問を始められる
    （本人の指摘：EURUSD 06-09 16:00 は下降の中のはらみ足、05-26 10:00 は上から来た流れで止まっているだけ）。"""
    out, cur, armed, clear = [], None, False, True      # 訪問は [最初, 最後, タッチの足の数, うちヒゲのタッチの数, 反応の足があるか]
    zone, top, thr = L - tol, L + tol, L - dep
    prev = False                                         # 1本前の足がタッチの足だったか
    cross = O is not None and O[start] > top             # 形成の最初の足が、帯の上（ブレイク側）から来た（第1.6版）
    for q in range(start, b):
        if cross and H[q] < zone:                        # (a) 帯から一度離れたら、横切ってきた動きは終わり
            cross = False
        elif cross and q > start and H[q] >= zone and H[q] >= H[q - 1] and C[q - 1] <= thr:
            cross, armed = False, True                   # (b) 下で終えた足のあと、高値を切り上げて帯へ戻ってきた
        away = C[q] <= thr and not cross
        wick = zone <= H[q] <= top
        touch = wick or zone <= Bt[q] <= top
        react = touch and not (prev and H[q] < H[q - 1])   # 帯に触れたまま高値を切り下げていく足は、反応ではない（第1.4版）
        if cur is not None:                                # 始まったが、まだ確定していない訪問
            if touch:
                cur[1], cur[2], cur[3], cur[4] = q, cur[2] + 1, cur[3] + wick, cur[4] or react
            if away:
                if cur[4]:                                 # 反応の足が1本もない訪問は数えない
                    out.append(cur[:4])
                cur, armed = None, True
        elif armed and touch:
            if clear or not out:
                cur = [q, q, 1, int(wick), react]
            else:                                          # 前の訪問の続き（間に空いた足がない）
                out[-1][1], out[-1][2], out[-1][3] = q, out[-1][2] + 1, out[-1][3] + wick
        elif away:
            armed = True
        if touch:
            clear = False
        elif H[q] < zone:
            clear = True
        prev = touch
    return [tuple(v) for v in out]


def _arrays(bars, p):
    """検出に使う配列（H・Bt・C・O）と、線の種類ごとの (値の系列, 山の印)。"""
    H = np.array([b["h"] for b in bars])
    C = np.array([b["c"] for b in bars])
    O = np.array([b["o"] for b in bars])
    Bt = np.maximum(O, C)
    series = {"wick": [H], "body": [Bt], "both": [H, Bt]}[p["line"]]
    return H, Bt, C, O, [(x, _pivots(x, p["k"])) for x in series]


def break_at(H, Bt, C, O, sp, a, b, p):
    """足 b が EQ 水準の確定ブレイク（買いの形）なら、その水準の dict、でなければ None。a＝b の1本前の ATR。
    sp：_arrays の (値の系列, 山の印) の組。足 b までの値だけを使う（山は、右の k 本が b の前までにそろうものだけ）。
    1h の検出（_events_long）と、1分足の執行の候補 eq17（exec_ltf、2026-11-24）が同じ判定を使う。"""
    k, N = p["k"], p["n"]
    if not a or b < 1 or C[b] <= C[b - 1]:
        return None
    tol, dep = p["tol"] * a, p["dep"] * a
    lo_v, hi_v = C[b - 1] - tol, C[b] - tol     # b−1 までは帯の中かそれより下、b の終値が帯を上に抜けた
    if hi_v <= lo_v:
        return None
    w0 = max(b - N, 0)
    cand = set()                                # 山の値。右の k 本が b の前の足までにそろっている山だけ（b−1−k まで）
    for x, pv in sp:
        idx = np.nonzero(pv[w0:b - k])[0] + w0
        cand |= {float(x[q]) for q in idx if lo_v <= x[q] < hi_v}
    best = None
    for L in sorted(cand):                      # 低い（直前の価格に近い）水準から。訪問が2回以上の水準を優先し、無ければ1回の訪問（タッチ4本以上）の水準
        over = np.nonzero(C[w0:b] > L + tol)[0]
        start = w0 + int(over[-1]) + 1 if len(over) else w0
        vs = visits(H, Bt, C, start, b, L, tol, dep, O if p.get("cross", True) else None)
        nt = sum(v[2] for v in vs)
        if not vs or (len(vs) < 2 and (vs[0][2] < p["cluster"] or vs[0][1] - vs[0][0] < p["cluster_span"])) or vs[-1][1] - vs[0][0] < p["sep"] or b - vs[-1][1] > p["recent"]:
            continue
        if best is None or (len(vs) >= 2 and best["touches"] < 2):
            best = dict(b=b, L=L, atr=a, touches=len(vs), nt=nt, span=b - vs[0][0], first=vs[0][0], last=vs[-1][1],
                        gap=bool(O[b] > L + tol))    # 窓：ブレイク足の始値が、もう帯の上にある
    return best


def _events_long(bars, atr, p):
    H, Bt, C, O, sp = _arrays(bars, p)
    out = []
    for b in range(p["n"] + p["k"] + 15, len(bars)):
        e = break_at(H, Bt, C, O, sp, atr[b - 1], b, p)
        if e:
            out.append(e)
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
