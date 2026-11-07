"""AOI（反応が集まっている価格帯）の検出と、そのブレイク事象（検出の第7版。第6版も PARAMS_V6 で再現できる）。

仕様と、各規則がどの判定から来たかの経緯は docs/algorithms/aoi-detection.md。
判定時点 t = ブレイク足 b の1本前までのデータだけを使う。コメントは上抜け（買い）の場合で書く。
下抜け（売り）は上下を反転する。

処理の流れ:
    find_reactions  反応（高値から θ×ATR 下がったもの）を全期間で列挙する
    detect          各足 b について、反応を価格の近さでまとめた候補（groups_of）から AOI を作り（zone_candidate）、
                    ブレイクされたものを事象にする
    mark_chain      同じ向きの事象が観測期間内に続いたものに印をつける
"""
import bisect
import datetime as dt
import random
import statistics as st

from .data import atr_series
from .splits import split_of

VERSION = 7      # 既定（PARAMS）の版。RP-001〜RP-003 の結果は第6版（PARAMS_V6、VERSION_V6）で作った
VERSION_V6 = 6

PARAMS_V6 = dict(
    k=3,             # 反応：左側 k 本より高い高値（低い安値）
    theta=1.0,       # 反応：その高値を越える前に theta×ATR 下がったら反応
    react_look=30,   # 反応を探す本数
    w=0.5,           # AOI：反応の高値が w×ATR 以内に集まっていたら同じAOI
    overshoot=1.0,   # ヒゲの反応：AOIの上端から overshoot×ATR 以内の高値で、実体の上端が上端 + ext×ATR 以下
    near_look=20,    # すぐ上の高値を測る本数（最初の反応の前。記録のみ）
    near=1.0,        # すぐ上の、より強いAOI：上端から near×ATR 以内（記録のみ）
    ext=0.1,         # ブレイク：終値がAOIの上端を ext×ATR 以上越える
    body_tol=0.3,    # 実体でのブレイク：始値・終値の高い方が上端 + body_tol×ATR を越える
    form_min=10,     # 形成期間（最初の反応からブレイク足までの本数）
    form_max=50,
    lookback=150,    # 反応を遡って集める本数
    min_react=2,     # 反応回数の下限（ヒゲの反応を除いて数える）
    horizon=20,      # 成果の観測期間（期間の分割の除外幅と連鎖の印に使う。AOIの定義には関わらない）
    brk=None,        # ブレイクの抜け幅の下限（×ATR）。None なら ext（第6版）。RP-003 の変種で使う
    brk_price=None,  # AOIの価格（反応の中央値）からの抜け幅の下限（×ATR）。None なら使わない（第6版）。RP-003 §5b
)

# 第7版（2026-11-06）：RP-003 §5b のブレイク判断のすり合わせで固定した規則。
# 終値が帯の端を越え、かつ AOIの価格（反応の中央値）から 0.32×ATR 以上抜けたらブレイク。それ以外は第6版と同じ。
PARAMS_V7 = dict(PARAMS_V6, brk=0.0, brk_price=0.32)
PARAMS_BREAK_V1 = PARAMS_V7      # RP-003 の最終確認での呼び名
PARAMS = PARAMS_V7


def brk_of(p):
    """ブレイク（と実体でのブレイク）とみなす終値の抜け幅の下限（×ATR）。"""
    return p["ext"] if p.get("brk") is None else p["brk"]


def body_hi(x):
    return max(x["o"], x["c"])


def body_lo(x):
    return min(x["o"], x["c"])


def find_reactions(bars, atr, p=PARAMS):
    """反応の一覧（確定した足の順）。各要素: dict(conf=確定した足, bar=高値の足, price, body=実体の端, kind)。

    反応 = 左側 k 本より高い高値のうち、その高値を越える前に theta×ATR 下がったもの。
    下がった足で確定する（右側の確定は待たない）。kind は高値 'H' / 安値 'L'。
    """
    k, out, n = p["k"], [], len(bars)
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


def groups_of(cand, A, p=PARAMS):
    """価格順に並べた反応 cand のうち、w×ATR 以内に集まり、min_react 回以上あるまとまり (s, e) の一覧。"""
    out = []
    for s in range(len(cand)):
        e = s
        while e + 1 < len(cand) and cand[e + 1]["price"] - cand[s]["price"] <= p["w"] * A:
            e += 1
        if e - s + 1 >= p["min_react"]:
            out.append((s, e))
    return out


def close_line(edge, d, A, p=PARAMS, price=None):
    """ブレイクとみなす終値の線：端 + brk×ATR。brk_price があれば、AOIの価格 + brk_price×ATR と遠いほう。"""
    line = edge + d * brk_of(p) * A
    if p.get("brk_price") is not None and price is not None:
        alt = price + d * p["brk_price"] * A
        line = max(line, alt) if d == 1 else min(line, alt)
    return line


def beyond(bars, q, edge, d, A, p=PARAMS, price=None):
    """足 q が実体でAOIを越えているか：終値がブレイクの線（close_line）、または実体が端 + max(body_tol, brk)×ATR を越える。

    brk は既定では ext（第6版）。RP-003 の変種では、抜け幅が brk 未満の足は「まだ抜けていない」とする。
    brk_price を使う版（RP-003 §5b）では、終値の線に AOIの価格からの抜け幅も求める（price を渡す）。
    """
    x = bars[q]
    kb = max(p["body_tol"], brk_of(p))
    line = close_line(edge, d, A, p, price)
    if d == 1:
        return x["c"] > line or body_hi(x) > edge + kb * A
    return x["c"] < line or body_lo(x) < edge - kb * A


def zone_candidate(bars, A, cand, s, e, groups, d, b, p=PARAMS):
    """まとまり cand[s:e+1] から、足 b でブレイクされたAOIを作る。条件を満たさなければ None。"""
    grp, others = cand[s:e + 1], cand[:s] + cand[e + 1:]
    tol = p["ext"] * A

    # 1. リセット：実体でAOIを越えた最後の足より前の反応は、すでにブレイクされた別のAOIのものとして除く
    edge0 = grp[-1]["price"] if d == 1 else grp[0]["price"]
    price0 = st.median(r["price"] for r in grp)          # brk_price を使う版だけで使う（リセット前のまとまりの中央値）
    reset = max(0, b - p["lookback"])
    for q in range(b - 1, reset - 1, -1):
        if beyond(bars, q, edge0, d, A, p, price0):
            reset = q + 1
            break
    grp = [r for r in grp if r["bar"] >= reset]
    others = [r for r in others if r["bar"] >= reset]
    if len(grp) < p["min_react"]:              # AOIそのものは、上端・下端の内側の反応だけで成り立つこと
        return None

    # 2. AOIの範囲と、ヒゲの反応（上端の上 overshoot×ATR 以内で、実体は上端 + ext×ATR 以内）
    top, bot = max(r["price"] for r in grp), min(r["price"] for r in grp)
    if d == 1:
        edge = top
        extra = [r for r in others if top < r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol]
    else:
        edge = bot
        extra = [r for r in others if bot - p["overshoot"] * A <= r["price"] < bot and r["body"] >= bot - tol]
    rs = sorted(grp + extra, key=lambda r: r["bar"])
    first = rs[0]["bar"]
    price = st.median(r["price"] for r in rs)            # AOIの価格（ヒゲの反応を含む反応の中央値）

    # 3. 形成期間：リセット後の最初の反応から10〜50本。50本より前にもこのAOIの価格への反応があれば対象外
    if not (p["form_min"] <= b - first <= p["form_max"]):
        return None
    for r in others:
        if r["bar"] >= b - p["form_max"]:
            continue
        if d == 1 and top - p["w"] * A <= r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol:
            return None
        if d == -1 and bot - p["overshoot"] * A <= r["price"] <= bot + p["w"] * A and r["body"] >= bot - tol:
            return None

    # 4. ブレイク：終値がブレイクの線を越える（既定では 端 + ext×ATR。close_line）
    c = bars[b]["c"]
    lim = edge + d * tol
    brk_line = close_line(edge, d, A, p, price)
    if not (c > brk_line if d == 1 else c < brk_line):
        return None

    # 5. 有効性：最初の反応からブレイク足の1本前まで、実体でブレイクする側の端を越えていない
    span = range(first, b)
    if any(beyond(bars, q, edge, d, A, p, price) for q in span):
        return None

    # 6. 記録のみの変数
    stronger = False      # すぐ上に、反応回数が同じか多く、まだブレイクされていないAOIがあるか
    for s2, e2 in groups:
        if (s2, e2) == (s, e) or e2 - s2 < e - s:
            continue
        top2, bot2 = cand[e2]["price"], cand[s2]["price"]
        if d == 1 and top < bot2 <= top + p["near"] * A and c <= top2 + tol:
            stronger = True
        if d == -1 and bot - p["near"] * A <= top2 < bot and c >= bot2 - tol:
            stronger = True
    if d == 1:            # 接触：AOIに届き、実体では越えなかった足
        touches = [q for q in span if bars[q]["h"] >= bot and body_hi(bars[q]) <= lim]
    else:
        touches = [q for q in span if bars[q]["l"] <= top and body_lo(bars[q]) >= lim]
    pre = range(max(0, first - p["near_look"]), first)   # 最初の反応の前の高値・終値までの距離
    if d == 1:
        near_ext = (max(bars[q]["h"] for q in pre) - edge) / A
        near_close = (max(bars[q]["c"] for q in pre) - edge) / A
    else:
        near_ext = (edge - min(bars[q]["l"] for q in pre)) / A
        near_close = (edge - min(bars[q]["c"] for q in pre)) / A
    return dict(top=top, bot=bot, rs=rs, n_core=len(grp), first=first, touches=touches, stronger=stronger,
                near_ext=near_ext, near_close=near_close)


def detect(bars, atr, reactions, p=PARAMS, b_range=None):
    """ブレイク事象の一覧。b_range を渡すと、その足だけを判定する（先読みの検査に使う）。

    同じ足で複数のAOIがブレイクされた場合は、反応回数が最も多く、次に幅の狭いAOIを1件とする。
    """
    confs = [r["conf"] for r in reactions]
    events = []
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    for b in rng:
        t = b - 1
        A = atr[t]
        if not A:
            continue
        upto = reactions[:bisect.bisect_right(confs, t)]      # t までに確定した反応（確定順）
        best = None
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


def mark_chain(events, horizon):
    """同じ向きの事象が horizon 本以内に先にあれば chain=True（前の事象だけを見て決める）。"""
    last = {}
    for e in events:
        e["chain"] = e["b"] - last.get(e["dir"], -10**9) <= horizon
        last[e["dir"]] = e["b"]
    return events


def detect_events(bars, p=PARAMS):
    """全期間のブレイク事象。返り値は (events, atr, reactions)。"""
    atr = atr_series(bars, 14)
    reactions = find_reactions(bars, atr, p)
    return mark_chain(detect(bars, atr, reactions, p), p["horizon"]), atr, reactions


def check_lookahead(bars, events, n=50, p=PARAMS, seed=1):
    """ランダムな n 件を、ブレイク足までで切ったデータで作り直し、同じ事象になるかを確かめる。不一致の件数を返す。"""
    rnd = random.Random(seed)
    ng = 0
    for ev in rnd.sample(events, min(n, len(events))):
        b = ev["b"]
        cut = bars[:b + 1]
        atr = atr_series(cut, 14)
        re_ev = detect(cut, atr, find_reactions(cut, atr, p), p, b_range=[b])
        same = re_ev and all(re_ev[0][key] == ev[key] for key in
                             ("dir", "zone_top", "zone_bot", "n_react", "formation"))
        ng += not same
    return ng
