"""RP-001：AOI（反応が集まっている価格帯）を検出し、そのブレイク事象を作る。

定義は docs/research-plans/001-protocol.md §1。判定時点 t = ブレイク足 b の1本前までのデータだけを使う。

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
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "stats"))
from build_events import atr_series, load  # noqa: E402

# ---- パラメータ（段階0で調整し、確定後に固定する）----
PARAMS = dict(
    k=3,             # 転換点：前後 k 本の中で最高値（最安値）
    theta=1.0,       # 反応：転換点から theta×ATR 以上離れたら反応
    react_look=30,   # 反応を探す本数（その間に転換点を越えたら反応ではない）
    w=0.5,           # 価格帯：反応価格の幅が w×ATR 以内なら同じAOI
    ext=0.1,         # ブレイク：終値が端を ext×ATR 以上越える
    form_min=10,     # 形成期間（最初の反応からブレイク足までの本数）
    form_max=50,
    min_react=2,     # 反応回数の下限
    horizon=10,      # 成果の観測期間（期間の分割の除外幅に使う）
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
    """反応の一覧。各要素: (確定する足, 転換点の足, 価格, 'H' or 'L')。"""
    k, out = p["k"], []
    n = len(bars)
    for i in range(k, n - k):
        A = atr[i]
        if not A:
            continue
        hs = [bars[j]["h"] for j in range(i - k, i + k + 1)]
        ls = [bars[j]["l"] for j in range(i - k, i + k + 1)]
        for kind in ("H", "L"):
            price = bars[i]["h"] if kind == "H" else bars[i]["l"]
            side = hs if kind == "H" else ls
            if kind == "H" and not (price == max(side) and price > max(hs[:k])):
                continue
            if kind == "L" and not (price == min(side) and price < min(ls[:k])):
                continue
            for j in range(i + 1, min(n, i + 1 + p["react_look"])):
                if kind == "H":
                    if bars[j]["h"] > price:
                        break
                    if bars[j]["l"] <= price - p["theta"] * A:
                        out.append((max(j, i + k), i, price, kind))
                        break
                else:
                    if bars[j]["l"] < price:
                        break
                    if bars[j]["h"] >= price + p["theta"] * A:
                        out.append((max(j, i + k), i, price, kind))
                        break
    return sorted(out)


def detect(bars, atr, reactions, p, b_range=None):
    """ブレイク事象の一覧。b_range を渡すと、その足だけを判定する（先読みの検査用）。"""
    events = []
    lo_b = p["form_min"] + 1
    rng = b_range if b_range is not None else range(lo_b, len(bars))
    ri = 0
    for b in rng:
        t = b - 1
        A = atr[t]
        if not A:
            continue
        # 判定時点 t までに確定し、形成期間の範囲に入る反応
        cand = [r for r in reactions if r[0] <= t and b - p["form_max"] <= r[1]]
        if len(cand) < p["min_react"]:
            continue
        cand.sort(key=lambda r: r[2])
        c = bars[b]["c"]
        best = None
        for s in range(len(cand)):
            e = s
            while e + 1 < len(cand) and cand[e + 1][2] - cand[s][2] <= p["w"] * A:
                e += 1
            grp = cand[s:e + 1]
            if len(grp) < p["min_react"]:
                continue
            up, dn = grp[-1][2], grp[0][2]
            first = min(r[1] for r in grp)
            if not (p["form_min"] <= b - first <= p["form_max"]):
                continue
            closes = [bars[q]["c"] for q in range(first, b)]
            for d in (1, -1):
                edge = up if d == 1 else dn
                lim = edge + d * p["ext"] * A
                broke = c > lim if d == 1 else c < lim
                if not broke:
                    continue
                valid = all(x <= lim for x in closes) if d == 1 else all(x >= lim for x in closes)
                if not valid:
                    continue
                key = (len(grp), -(up - dn))
                if best is None or key > best[0]:
                    best = (key, d, grp, up, dn, first)
        if best is None:
            continue
        _, d, grp, up, dn, first = best
        prices = [r[2] for r in grp]
        events.append(dict(
            b=b, time_utc=dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            dir="long" if d == 1 else "short", split=split_of(bars, b, p["horizon"]),
            zone_price=st.median(prices), zone_top=up, zone_bot=dn, atr=A,
            n_react=len(grp), density_atr=(st.pstdev(prices) / A),
            formation=b - first, first_react=first,
            reactions=[dict(bar=r[1], price=r[2], kind=r[3], confirmed=r[0]) for r in grp],
        ))
    return events


def build(bars, p=PARAMS):
    atr = atr_series(bars, 14)
    reactions = find_reactions(bars, atr, p)
    return detect(bars, atr, reactions, p), atr, reactions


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
    from collections import Counter
    print(f"反応 {len(reactions):,}件 / 事象 {len(events):,}件", dict(Counter(e["split"] for e in events)))
    Path(a.out).write_text(json.dumps(dict(params=PARAMS, events=events), ensure_ascii=False))
    if a.check:
        ok = check_lookahead(bars, events, a.check)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
