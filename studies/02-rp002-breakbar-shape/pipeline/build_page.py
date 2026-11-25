"""RP-002 の報告ページ（studies/02-rp002-breakbar-shape/results/shape_page.html）を作る。

使い方: python3 studies/02-rp002-breakbar-shape/pipeline/build_page.py   （先に analysis.py を実行）
内容:   形のグループごとの事象のチャート（学習用、乱数シード固定）、形の三角図、10分位、定義の探索、
        成果の測り方による見え方の違い。チャートの成果は描画用に計算し直し、テーブルの値と一致することを確かめる。
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from common import HORIZON, RESULTS, RP001_EVENTS, SEED, SL_EXTRA_ATR, SPREAD, TABLE

from breakout.data import load_bars

HERE = Path(__file__).resolve().parent
PAD = 10
PER_DIR = 4          # グループごとに買い4件・売り4件


def chart_item(bars, e, row, group):
    b, d, A, A_f = e["b"], (1 if e["dir"] == "long" else -1), e["atr"], row["a_f"]
    x = bars[b]
    if d == 1:
        entry = x["c"] + SPREAD
        lv = dict(entry=entry, up=entry + A_f, dn=entry - A_f, deny=x["l"] - (SPREAD + SL_EXTRA_ATR * A))
        hit_dn = lambda y: y["l"] <= lv["dn"]
        hit_up = lambda y: y["h"] >= lv["up"]
    else:
        entry = x["c"]
        up_ask, dn_ask = entry - A_f, entry + A_f           # 売り：目標・否定は ask で判定
        lv = dict(entry=entry, up=up_ask - SPREAD, dn=dn_ask - SPREAD, deny=x["h"] + SL_EXTRA_ATR * A)
        hit_dn = lambda y: y["h"] + SPREAD >= dn_ask
        hit_up = lambda y: y["l"] + SPREAD <= up_ask
    first, kind = None, "none"
    for i in range(b + 1, min(len(bars), b + 1 + HORIZON)):
        y = bars[i]
        if hit_dn(y):
            first, kind = i, "lose"
            break
        if hit_up(y):
            first, kind = i, "win"
            break
    assert kind == row["fx_kind"], f"成果の再計算がテーブルと一致しない: b={b} {kind} {row['fx_kind']}"
    s = e["first_react"] - PAD
    end = min(len(bars), b + 1 + HORIZON)
    win = bars[s:end]
    return dict(group=group, time=e["time_utc"][:16].replace("T", " "), dir=e["dir"],
                t=[y["t"] for y in win], o=[y["o"] for y in win], h=[y["h"] for y in win],
                l=[y["l"] for y in win], c=[y["c"] for y in win], brk=b - s,
                zone=[e["zone_bot"], e["zone_top"]], reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
                lv={k: round(v, 3) for k, v in lv.items()}, first=None if first is None else first - s, kind=kind,
                f=dict(wick_brk=round(row["wick_brk"], 2), wick_opp=round(row["wick_opp"], 2), body_r=round(row["body_r"], 2),
                       size=round(row["size"], 2), a_f=round(A_f, 2), dist=round(row["dist"], 2), ext_hit1=int(row["ext_hit1"])))


def main():
    bars = load_bars()
    ev = {e["b"]: e for e in json.loads(RP001_EVENTS.read_text())["events"]}
    d = pd.read_csv(TABLE)
    rng = np.random.default_rng(SEED)
    groups = [("small_body", "実体が小さい（実体の比率 ≤ 0.30）", d["body_r"] <= 0.30),
              ("long_wick", "ブレイク方向のヒゲが長い（≥ 0.45）", d["wick_brk"] >= 0.45),
              ("full_body", "実体が大きい（実体の比率 上位10%）", d["body_r"] >= d["body_r"].quantile(.9)),
              ("random", "ランダム", pd.Series(True, index=d.index))]
    items, used = [], set()
    for key, _, m in groups:
        for dr in ("long", "short"):
            pool = d[m & (d["dir"] == dr) & ~d["b"].isin(used)]
            for _, row in pool.loc[rng.choice(pool.index, PER_DIR, replace=False)].sort_values("b").iterrows():
                used.add(row["b"])
                items.append(chart_item(bars, ev[row["b"]], row, key))

    # 成果の測り方による見え方の違い（記述）：実体の比率の5分位ごとに、固定の線とブレイク足否定の2つの成果
    q = pd.qcut(d["body_r"].rank(method="first"), 5, labels=False)
    lens = [dict(k=int(k), n=int((q == k).sum()), fx=float(d.loc[q == k, "fx_win"].mean()),
                 deny=float(d.loc[q == k, "ext_hit1"].mean()), dist=float(d.loc[q == k, "dist"].median()),
                 lo=float(d.loc[q == k, "body_r"].min()), hi=float(d.loc[q == k, "body_r"].max())) for k in range(5)]

    data = dict(items=items, groups={k: v for k, v, _ in groups}, res=json.loads((RESULTS / "shape.json").read_text()),
                lens=lens, n=len(d),
                posthoc=open(RESULTS / "posthoc_wick.out").read())
    html = (HERE / "page_template.html").read_text().replace("/*DATA*/null", json.dumps(data, ensure_ascii=False,
                                                                                         separators=(",", ":")))
    (RESULTS / "shape_page.html").write_text(html)
    print(f"{RESULTS / 'shape_page.html'}: チャート {len(items)}件、{len(html) / 1024:.0f} KB")
    print("lens:", [(r["k"], round(r["fx"], 3), round(r["deny"], 3), round(r["dist"], 2)) for r in lens])


if __name__ == "__main__":
    main()
