"""RP-001：AOI（反応が集まっている価格帯）を検出し、そのブレイク事象を作る。

定義は docs/research-plans/001-protocol.md §1.2。判定時点 t = ブレイク足 b の1本前までのデータだけを使う。
上抜けの場合を書く（下抜けは上下を反転）。

第3版（2026-11-05）：第1版を土台に、第1回・第2回のAOI判定のフィードバックで3点を直した。
1. ブレイク直前の反応も数える：転換点の右側 k 本の確定を待たず、「左側 k 本より高い高値から、
   それを越える前に θ×ATR 下がった」時点で反応とする。
2. ヒゲがAOIを越えた反応も数える：高値がAOIの上端より上（1ATR以内）でも、実体の上端がAOIの上端を
   越えていなければ、そのAOIへの反応に数える（実体ベースの判断）。ただしAOIそのものは、上端・下端の
   内側にある2回以上の反応で成り立つことを条件にする。
3. すぐ上の高値を記録する：最初の反応の前20本で、AOIの上端より上にある最も高い高値までの距離（ATR単位）と、
   最も高い終値までの距離を、事象の変数として残す。第1回の判定では、この距離だけでは「呼べる」と「迷う・呼べない」
   を分けられなかったので、除外の条件にはせず、成否への影響を分析で確かめる。
第2版（反応を価格帯への接触で数える方法）は、AOIに届いていない足や、実体がAOIの反対側にある足まで
反応に数えてしまったので採用しない。

第4版（2026-11-05）：第3回の判定を受けて3点を直した。
4. 有効性を実体で判定する：反応と反応の間に、実体（始値・終値の高い方）が上端 + body_tol×ATR を越えた足が
   あれば、すでにブレイクされているので事象にしない（窓を開けて上で始まった足も含む）。終値の条件
   （上端 + ext×ATR 以下）は従来どおり。
   ヒゲの反応も、実体の上端が上端 + ext×ATR 以内なら数える。
5. すぐ上の、より強いAOIを記録する：上端から near×ATR 以内の上に、反応回数が同じか多く、まだブレイクされていない
   AOIがあるかを stronger_above として残す。除外の条件にすると、判定で「呼べる」とした事象も多く外れたので、
   変数として成否への影響を確かめる。
6. 接触の本数を記録する：反応（θ×ATR 下がったもの）とは別に、AOIに届いて実体では越えなかった足の本数を
   n_touch として残す（ブレイク直前のもみ合いを含む）。

第5版（2026-11-05）：形成期間を、AOIの本当の最初の反応から測る。反応を直近 lookback 本まで遡って集め、
最初の反応がブレイク足から form_max 本より前なら対象外にする。10〜50本の条件は、1h足の実体ブレイクが
有効な規模のAOIに限るためのもので、形成期間が長すぎるAOIは、もっと長い時間足でのブレイクを待つべきだから。
（第4版までは直近50本の反応だけを見ていたので、50本より前から続くAOIも、50本以内の部分だけで数えていた。）

第6版（2026-11-05）：実体でのブレイクがあれば、AOIはリセットされる。遡って集めた反応のうち、実体（終値が
端 + ext×ATR、または始値・終値の高い方が端 + body_tol×ATR）でAOIを越えた最後の足より前のものは、
すでにブレイクされた別のAOIの反応として数えない。形成期間は、リセット後の最初の反応から測る。

使い方:
    python3 stats/rp001/detect_aoi.py                 # → stats/rp001/aoi_events.json
    python3 stats/rp001/detect_aoi.py --check 50      # 先読みの検査（ランダム50件を、切ったデータで作り直す）
"""
import argparse
import datetime as dt
import json
import random
import statistics as st
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stats"))
from build_events import atr_series, load  # noqa: E402

VERSION = 6
# ---- パラメータ（段階0で調整し、確定後に固定する）----
PARAMS = dict(
    k=3,             # 反応：左側 k 本より高い高値（低い安値）
    theta=1.0,       # 反応：その高値を越える前に theta×ATR 下がったら反応
    react_look=30,   # 反応を探す本数
    w=0.5,           # AOI：反応の高値が w×ATR 以内に集まっていたら同じAOI
    overshoot=1.0,   # ヒゲの反応：AOIの上端から overshoot×ATR 以内の高値で、実体の上端がAOIの上端以下
    near_look=20,    # すぐ上の高値を測る本数（最初の反応の前）
    near=1.0,        # すぐ上の、より強いAOI（記録のみ）：上端から near×ATR 以内
    ext=0.1,         # ブレイク：終値がAOIの上端を ext×ATR 以上越える
    body_tol=0.3,    # 有効性：実体がAOIの上端を body_tol×ATR 以上越えた足があれば、ブレイク済み
    form_min=10,     # 形成期間（最初の反応からブレイク足までの本数）
    form_max=50,
    lookback=150,    # 反応を遡って集める本数（最初の反応が form_max より前のAOIを見分けるため）
    min_react=2,     # 反応回数の下限（ヒゲの反応を除いて数える）
    horizon=20,      # 成果の観測期間（期間の分割の除外幅と連鎖の印に使う。AOIの定義には関わらない）
)

D = lambda s: int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())
# 期間の分割（001-aoi-breakbar-sem.md §9）
PERIODS = [
    ("explore", D("2015-01-01"), D("2023-01-01")),
    ("confirm", D("2023-01-01"), D("2025-01-01")),
    ("explore", D("2025-01-01"), D("2026-04-27")),
    ("holdout", D("2026-05-01"), D("2026-08-28")),
    ("explore", D("2026-09-01"), D("2100-01-01")),
]


def period_of(ts):
    for name, a, b in PERIODS:
        if a <= ts < b:
            return name, b
    return "purged", None


def split_of(bars, b, horizon):
    """ブレイク足 b の区分。成果の観測期間（b+1〜b+horizon）が区分の境界をまたぐ事象は除外する。"""
    name, end = period_of(bars[b]["t"])
    if name == "purged":
        return "purged"
    last = bars[min(b + horizon, len(bars) - 1)]["t"]
    return name if last < end else "purged"


def find_reactions(bars, atr, p):
    """反応の一覧。各要素: dict(conf=確定する足, bar=高値（安値）の足, price, body=実体の端, kind='H'|'L')。"""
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
            body = max(x["o"], x["c"]) if kind == "H" else min(x["o"], x["c"])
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


def groups_of(cand, A, p):
    """反応の高値（安値）が w×ATR 以内に集まったグループ（内側の反応が min_react 回以上）の一覧。"""
    out = []
    for s_ in range(len(cand)):
        e = s_
        while e + 1 < len(cand) and cand[e + 1]["price"] - cand[s_]["price"] <= p["w"] * A:
            e += 1
        if e - s_ + 1 >= p["min_react"]:
            out.append((s_, e))
    return out


def body_hi(x):
    return max(x["o"], x["c"])


def body_lo(x):
    return min(x["o"], x["c"])


def beyond(bars, q, edge, d, A, p):
    """足 q が、終値または実体で AOI のブレイクする側の端を越えているか（実体でのブレイク）。"""
    x = bars[q]
    if d == 1:
        return x["c"] > edge + p["ext"] * A or body_hi(x) > edge + p["body_tol"] * A
    return x["c"] < edge - p["ext"] * A or body_lo(x) < edge - p["body_tol"] * A


def zone_candidate(bars, A, cand, s_, e, groups, d, b, p):
    """グループ cand[s_:e+1] から、AOIの候補を作る。条件を満たさなければ None。"""
    grp, others = cand[s_:e + 1], cand[:s_] + cand[e + 1:]
    tol = p["ext"] * A
    # リセット：実体でAOIを越えた最後の足より前の反応は、別の（すでにブレイクされた）AOIのものとして除く
    edge0 = grp[-1]["price"] if d == 1 else grp[0]["price"]
    reset = max(0, b - p["lookback"])
    for q in range(b - 1, reset - 1, -1):
        if beyond(bars, q, edge0, d, A, p):
            reset = q + 1
            break
    grp = [r for r in grp if r["bar"] >= reset]
    others = [r for r in others if r["bar"] >= reset]
    if len(grp) < p["min_react"]:              # AOIそのものは、上端・下端の内側の反応だけで成り立つこと
        return None
    top, bot = max(r["price"] for r in grp), min(r["price"] for r in grp)
    if d == 1:
        edge = top
        extra = [r for r in others if top < r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol]
    else:
        edge = bot
        extra = [r for r in others if bot - p["overshoot"] * A <= r["price"] < bot and r["body"] >= bot - tol]
    rs = sorted(grp + extra, key=lambda r: r["bar"])
    first = rs[0]["bar"]
    if not (p["form_min"] <= b - first <= p["form_max"]):
        return None
    # リセット以降で form_max より前にも、このAOIの価格への反応があれば、形成期間が長すぎるので対象外
    for r in others:
        if r["bar"] >= b - p["form_max"]:
            continue
        if d == 1 and top - p["w"] * A <= r["price"] <= top + p["overshoot"] * A and r["body"] <= top + tol:
            return None
        if d == -1 and bot - p["overshoot"] * A <= r["price"] <= bot + p["w"] * A and r["body"] >= bot - tol:
            return None
    c = bars[b]["c"]
    lim = edge + d * tol
    if not (c > lim if d == 1 else c < lim):
        return None
    # 有効性：最初の反応からブレイク足の1本前まで、実体でブレイクする側の端を越えていない
    # （上端・下端がリセット後の反応で決まり直すので、ここで確かめ直す）
    span = range(first, b)
    if any(beyond(bars, q, edge, d, A, p) for q in span):
        return None
    # すぐ上（下）に、反応回数が同じか多く、まだブレイクされていないAOIがあるか（記録のみ）
    stronger = False
    for s2, e2 in groups:
        if (s2, e2) == (s_, e) or e2 - s2 < e - s_:
            continue
        top2, bot2 = cand[e2]["price"], cand[s2]["price"]
        if d == 1 and top < bot2 <= top + p["near"] * A and c <= top2 + tol:
            stronger = True
        if d == -1 and bot - p["near"] * A <= top2 < bot and c >= bot2 - tol:
            stronger = True
    # 接触の本数：AOIに届き、実体では越えなかった足（記録のみ）
    if d == 1:
        touches = [q for q in span if bars[q]["h"] >= bot and body_hi(bars[q]) <= lim]
    else:
        touches = [q for q in span if bars[q]["l"] <= top and body_lo(bars[q]) >= lim]
    # すぐ上（下）の高値（安値）と終値：最初の反応の前 near_look 本（記録のみ）
    pre = range(max(0, first - p["near_look"]), first)
    if d == 1:
        near_ext = (max(bars[q]["h"] for q in pre) - edge) / A
        near_close = (max(bars[q]["c"] for q in pre) - edge) / A
    else:
        near_ext = (edge - min(bars[q]["l"] for q in pre)) / A
        near_close = (edge - min(bars[q]["c"] for q in pre)) / A
    return dict(top=top, bot=bot, rs=rs, n_core=len(grp), first=first, touches=touches, stronger=stronger,
                near_ext=near_ext, near_close=near_close)


def detect(bars, atr, reactions, p, b_range=None):
    """ブレイク事象の一覧。b_range を渡すと、その足だけを判定する（先読みの検査用）。"""
    events = []
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    for b in rng:
        t = b - 1
        A = atr[t]
        if not A:
            continue
        best = None
        for d, kind in ((1, "H"), (-1, "L")):
            cand = [r for r in reactions if r["kind"] == kind and r["conf"] <= t and b - p["lookback"] <= r["bar"]]
            if len(cand) < p["min_react"]:
                continue
            cand.sort(key=lambda r: r["price"])
            groups = groups_of(cand, A, p)
            for s_, e in groups:
                z = zone_candidate(bars, A, cand, s_, e, groups, d, b, p)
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
            n_react=len(z["rs"]), n_overshoot=len(z["rs"]) - z["n_core"], n_touch=len(z["touches"]), touch_bars=z["touches"],
            density_atr=st.pstdev(prices) / A,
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


def build(bars, p=PARAMS):
    atr = atr_series(bars, 14)
    reactions = find_reactions(bars, atr, p)
    return mark_chain(detect(bars, atr, reactions, p), p["horizon"]), atr, reactions


def check_lookahead(bars, events, n, p=PARAMS):
    """ランダムな n 件について、ブレイク足 b までで切ったデータで作り直し、同じ事象になるかを確かめる。"""
    rnd = random.Random(1)
    ng = 0
    for ev in rnd.sample(events, min(n, len(events))):
        b = ev["b"]
        cut = bars[:b + 1]
        atr = atr_series(cut, 14)
        re_ev = detect(cut, atr, find_reactions(cut, atr, p), p, b_range=[b])
        same = re_ev and all(re_ev[0][key] == ev[key] for key in
                             ("dir", "zone_top", "zone_bot", "n_react", "formation"))
        ng += not same
    print(f"先読みの検査: {min(n, len(events))}件中 不一致 {ng}件")
    return ng == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json"))
    ap.add_argument("--out", default=str(ROOT / "stats/rp001/aoi_events.json"))
    ap.add_argument("--check", type=int, default=0)
    a = ap.parse_args()

    bars = load(a.data)
    events, _, reactions = build(bars)
    ex = [e for e in events if e["split"] == "explore"]
    print(f"第{VERSION}版 反応 {len(reactions):,}件 / 事象 {len(events):,}件", dict(Counter(e["split"] for e in events)))
    print("反応回数（探索期間）", dict(sorted(Counter(min(e["n_react"], 6) for e in ex).items())),
          "／ヒゲの反応を含む", sum(e["n_overshoot"] > 0 for e in ex), "／連鎖の印", sum(e["chain"] for e in ex),
          "／接触の本数の中央値", st.median(e["n_touch"] for e in ex))
    Path(a.out).write_text(json.dumps(dict(version=VERSION, params=PARAMS, events=events), ensure_ascii=False))
    if a.check:
        ok = check_lookahead(bars, events, a.check)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
