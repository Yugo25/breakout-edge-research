"""RP-004 の報告ページ（studies/04-rp004-break-quality/results/quality_page.html）を作る。

使い方: python3 studies/04-rp004-break-quality/pipeline/build_page.py   （先に build_table.py・stage2_describe.py・stage2_rr.py）
内容:   形の点数の5分位ごとの事象のチャート（各4件、乱数シード固定）と、本人が判定で「続伸する形／続伸しない形」とした足
        （各8件）のチャート。表示は「R（SL はブレイク足の外）」と「±1×ATR(形成期間)」を切り替える。
        チャートの成果は描画用に計算し直し、テーブル・hit_kr の値と一致することを確かめる。探索期間の事象だけを使う。
"""
import base64
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from common import EVENTS, EXT_HORIZON, RESULTS, SEED, WORK

from breakout.data import load_bars
from breakout.outcomes import hit_kr

HERE = Path(__file__).resolve().parent
SPREAD, SLX, PAD, MULTS = 0.35, 0.05, 10, (1.0, 1.5, 5.0)


def first_touch(bars, b, d, hit_up, hit_dn):
    for i in range(b + 1, min(len(bars), b + 1 + EXT_HORIZON)):
        y = bars[i]
        if hit_dn(y):
            return i, "lose"
        if hit_up(y):
            return i, "win"
    return None, "none"


def item(bars, e, row, group, verdict=None):
    b, d, A, A_f = e["b"], (1 if e["dir"] == "long" else -1), e["atr"], row["a_f"]
    x = bars[b]
    if d == 1:
        entry_ask = x["c"] + SPREAD
        sl = x["l"] - (SPREAD + SLX * A)
        R = entry_ask - sl
        lv = dict(entry=x["c"], sl=sl, **{f"tp{k:g}": entry_ask + k * R for k in MULTS},
                  fxup=entry_ask + A_f, fxdn=entry_ask - A_f)
        up = lambda v: (lambda y: y["h"] >= v)
        dn = lambda v: (lambda y: y["l"] <= v)
    else:
        entry = x["c"]
        sl_ask = x["h"] + SPREAD + SLX * A
        R = sl_ask - entry
        lv = dict(entry=entry, sl=sl_ask - SPREAD, **{f"tp{k:g}": entry - k * R - SPREAD for k in MULTS},
                  fxup=entry - A_f - SPREAD, fxdn=entry + A_f - SPREAD)
        up = lambda v: (lambda y: y["l"] <= v)
        dn = lambda v: (lambda y: y["h"] >= v)
    out = {}
    for k in MULTS:
        i, kind = first_touch(bars, b, d, up(lv[f"tp{k:g}"]), dn(lv["sl"]))
        ref = hit_kr(bars, b, d, A, SPREAD, k, SLX, EXT_HORIZON)["hit"]
        assert int(kind == "win") == ref, f"R の再計算が一致しない b={b} k={k}"
        out[f"r{k:g}"] = dict(i=None if i is None else i - (e["first_react"] - PAD), kind=kind)
    i, kind = first_touch(bars, b, d, up(lv["fxup"]), dn(lv["fxdn"]))
    assert int(kind == "win") == int(row["fx_win"]), f"fx の再計算が一致しない b={b}"
    out["fx"] = dict(i=None if i is None else i - (e["first_react"] - PAD), kind=kind)
    s = e["first_react"] - PAD
    win = bars[s:min(len(bars), b + 1 + EXT_HORIZON)]
    return dict(group=group, time=e["time_utc"][:16].replace("T", " "), dir=e["dir"], verdict=verdict,
                t=[y["t"] for y in win], o=[y["o"] for y in win], h=[y["h"] for y in win], l=[y["l"] for y in win],
                c=[y["c"] for y in win], brk=b - s, zone=[e["zone_bot"], e["zone_top"]], price=e["zone_price"],
                reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
                lv={k: round(v, 3) for k, v in lv.items()}, out=out,
                f=dict(score=round(row["score"], 3), ratio=round(row["ratio"], 2), body=round(row["body_atr"], 2),
                       pen=round(row["pen_mid"], 2), risk=round(R / A, 2), a_f=round(A_f, 2)))


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return [c - h, c + h]


def main():
    bars = load_bars()
    ev = {e["b"]: e for e in json.loads(EVENTS.read_text())["events"]}
    t = pd.read_csv(WORK / "table.csv")
    rng = np.random.default_rng(SEED)
    t["q"] = pd.qcut(t["score"], 5, labels=[1, 2, 3, 4, 5]).astype(int)

    D = RESULTS / "quality_review"
    js = []
    for r in range(1, 7):
        k = pd.read_csv(D / f"round{r}_key.csv").merge(pd.read_csv(D / f"round{r}_answers.csv"), on="id")
        if "repeat_of" in k.columns:
            k = k[k["repeat_of"].isna()]
        js.append(k[["b", "verdict", "note"]])
    judged = pd.concat(js).merge(t, on="b")

    groups = {f"q{q}": f"点数 5分位 {q}" + ("（続伸する形に近い）" if q == 1 else "（続伸しない形に近い）" if q == 5 else "") for q in range(1, 6)}
    groups.update(ng="あなたが「続伸しない形」とした足", ok="あなたが「続伸する形」とした足")
    items, used = [], set()
    for q in range(1, 6):
        for dr in ("long", "short"):
            pool = t[(t["q"] == q) & (t["dir"] == dr)]
            for _, row in pool.loc[rng.choice(pool.index, 2, replace=False)].sort_values("b").iterrows():
                used.add(row["b"])
                items.append(item(bars, ev[row["b"]], row, f"q{q}"))
    for v in ("ng", "ok"):
        pool = judged[(judged["verdict"] == v) & ~judged["b"].isin(used)].drop_duplicates("b")
        for _, row in pool.loc[rng.choice(pool.index, 8, replace=False)].sort_values("b").iterrows():
            items.append(item(bars, ev[row["b"]], row, v, v))

    jstat = {}
    for v in ("ok", "ng", "maybe"):
        g = judged[judged["verdict"] == v]
        jstat[v] = dict(n=len(g), fx=float(g["fx_win"].mean()), ci=wilson(int(g["fx_win"].sum()), len(g)), rw=float(g["rw"].mean()))
    rr = pd.read_csv(RESULTS / "stage2_rr.csv")
    qs = pd.read_csv(RESULTS / "stage2_quintiles.csv")
    img = lambda p: "data:image/png;base64," + base64.b64encode((RESULTS / p).read_bytes()).decode()
    data = dict(items=items, groups=groups, n=len(t), jstat=jstat, desc=json.loads((RESULTS / "stage2_describe.json").read_text()),
                quint=qs.to_dict("records"), rr=rr.to_dict("records"), img1=img("stage2_quintiles.png"), img2=img("stage2_rr.png"))
    page = (HERE / "page_template.html").read_text().replace("/*DATA*/null", json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    (RESULTS / "quality_page.html").write_text(page)
    print(RESULTS / "quality_page.html", f"{len(page) // 1024} KB", {k: (v["n"], round(v["fx"], 3)) for k, v in jstat.items()})


if __name__ == "__main__":
    main()
