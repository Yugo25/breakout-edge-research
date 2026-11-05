"""RP-001：AOI（反応が集まっている価格帯）を検出し、そのブレイク事象を作る。

定義は docs/research-plans/001-protocol.md §1。判定時点 t = ブレイク足 b の1本前までのデータだけを使う。

第2版（2026-11-05、第1回のAOI判定を受けて改訂）:
- AOIの価格 P を「終値が越えていない価格（実体の天井・床）」とし、価格帯は P から band×ATR 内側までとした。
- 反応を「転換点から1ATR離れたもの」から、「価格帯に届き、届いた中での高値（安値）から retreat×ATR 離れたもの」に変えた。
  ヒゲが P を越えても、終値が越えなければ反応として数える（実体ベースの判断）。
- AOIの始まり：判定時点までの50本の中で、終値が P を ext×ATR より大きく越えた最後の足の次から数える。
  それより前の値動き（反対側にいた時期など）は、このAOIの反応には数えない。
- 同じ向きの事象が観測期間（10本）以内に続いた場合（上昇の途中で次々に古い高値を抜ける連鎖）は、chain=True の印をつける。
  後の事象を使って前の事象を選ぶと先読みになるので、事象は除かずに残し、統計では日付のクラスタで依存を扱う。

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

VERSION = 2
# ---- パラメータ（段階0で調整し、確定後に固定する）----
PARAMS = dict(
    k=3,             # 転換点：前後 k 本の中で最高値（最安値）。AOIの価格の候補を作る
    band=0.5,        # 価格帯：AOIの価格 P から band×ATR 内側まで
    retreat=1.5,     # 反応：価格帯に届いたあと、その中での高値（安値）から retreat×ATR 離れたら1回
    ext=0.1,         # ブレイク：終値が P を ext×ATR 以上越える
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


def find_pivots(bars, k):
    """転換点の一覧。(確定する足 = i+k, 転換点の足 i, 価格, 'H' or 'L')。"""
    out = []
    for i in range(k, len(bars) - k):
        hs = [bars[j]["h"] for j in range(i - k, i + k + 1)]
        ls = [bars[j]["l"] for j in range(i - k, i + k + 1)]
        if bars[i]["h"] == max(hs) and bars[i]["h"] > max(hs[:k]):
            out.append((i + k, i, bars[i]["h"], "H"))
        if bars[i]["l"] == min(ls) and bars[i]["l"] < min(ls[:k]):
            out.append((i + k, i, bars[i]["l"], "L"))
    return out


def reactions_at(bars, P, d, A, lo, t, p):
    """AOIの価格 P への反応（lo〜t の足）。d = 1 なら上にある価格帯（抵抗）、-1 なら下（支持）。
    価格帯に届いてから、届いた中での高値（安値）から retreat×ATR 離れた時点で1回と数える。
    t までに離れきっていない接触は数えない。"""
    near = P - d * p["band"] * A         # 価格帯の手前側の端
    out, start, extreme, ext_bar = [], None, None, None
    for q in range(lo, t + 1):
        x = bars[q]
        reach = x["h"] >= near if d == 1 else x["l"] <= near
        if start is None and reach:
            start, extreme, ext_bar = q, (x["h"] if d == 1 else x["l"]), q
        if start is not None:
            v = x["h"] if d == 1 else x["l"]
            if (d == 1 and v > extreme) or (d == -1 and v < extreme):
                extreme, ext_bar = v, q
            back = (x["l"] <= extreme - p["retreat"] * A) if d == 1 else (x["h"] >= extreme + p["retreat"] * A)
            if back:
                out.append(dict(start=start, bar=ext_bar, price=extreme, confirmed=q))
                start = None
    return out


def detect(bars, atr, pivots, p, b_range=None):
    """ブレイク事象の一覧。b_range を渡すと、その足だけを判定する（先読みの検査用）。"""
    by_conf = {}
    for pv in pivots:
        by_conf.setdefault(pv[0], []).append(pv)
    events = []
    rng = b_range if b_range is not None else range(p["form_max"] + p["k"], len(bars))
    for b in rng:
        t = b - 1
        A = atr[t]
        if not A:
            continue
        lo = b - p["form_max"]
        c = bars[b]["c"]
        best = None
        seen = set()
        for conf in range(lo + p["k"], t + 1):
            for _, i, P, kind in by_conf.get(conf, []):
                d = 1 if kind == "H" else -1          # 高値の転換点 → 上抜け、安値 → 下抜け
                key = (kind, round(P / (0.05 * A)))
                if key in seen:
                    continue
                seen.add(key)
                broke = c > P + p["ext"] * A if d == 1 else c < P - p["ext"] * A
                if not broke:
                    continue
                lim = P + d * p["ext"] * A
                start = lo                               # AOIの始まり：終値で lim を越えた最後の足の次
                for q in range(t, lo - 1, -1):
                    if (d == 1 and bars[q]["c"] > lim) or (d == -1 and bars[q]["c"] < lim):
                        start = q + 1
                        break
                rs = reactions_at(bars, P, d, A, start, t, p)
                if len(rs) < p["min_react"]:
                    continue
                form = b - rs[0]["start"]
                if not (p["form_min"] <= form <= p["form_max"]):
                    continue
                score = (len(rs), -abs(c - P))
                if best is None or score > best[0]:
                    best = (score, d, P, rs, form)
        if best is None:
            continue
        _, d, P, rs, form = best
        prices = [r["price"] for r in rs]
        events.append(dict(
            b=b, time_utc=dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
            dir="long" if d == 1 else "short", split=split_of(bars, b, p["horizon"]),
            zone_price=P, zone_top=max(P, P - d * p["band"] * A), zone_bot=min(P, P - d * p["band"] * A), atr=A,
            n_react=len(rs), density_atr=st.pstdev(prices) / A,
            formation=form, first_react=rs[0]["start"], reactions=rs,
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
    pivots = find_pivots(bars, p["k"])
    return mark_chain(detect(bars, atr, pivots, p), p["horizon"]), atr, pivots


def check_lookahead(bars, events, n, p=PARAMS):
    """ランダムな n 件について、ブレイク足 b までで切ったデータで作り直し、同じ事象になるかを確かめる。"""
    rnd = random.Random(1)
    ng = 0
    for ev in rnd.sample(events, min(n, len(events))):
        b = ev["b"]
        cut = bars[:b + 1]
        atr = atr_series(cut, 14)
        re_ev = detect(cut, atr, find_pivots(cut, p["k"]), p, b_range=[b])
        same = re_ev and all(re_ev[0][key] == ev[key] for key in
                             ("dir", "zone_price", "n_react", "formation"))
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
    events, _, pivots = build(bars)
    print(f"第{VERSION}版 転換点 {len(pivots):,}件 / 事象 {len(events):,}件", dict(Counter(e["split"] for e in events)))
    ex = [e for e in events if e["split"] == "explore"]
    print("連鎖の印", sum(e["chain"] for e in ex), "/", len(ex))
    print("反応回数（探索期間）", dict(sorted(Counter(min(e["n_react"], 6) for e in ex).items())))
    Path(a.out).write_text(json.dumps(dict(version=VERSION, params=PARAMS, events=events), ensure_ascii=False))
    if a.check:
        ok = check_lookahead(bars, events, a.check)
        sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
