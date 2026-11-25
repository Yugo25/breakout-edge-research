"""RP-003 手順3：報告ページ（studies/03-rp003-break-confirmation/results/break_page.html）を作る。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/build_page.py   （先に compare.py を実行）
内容:   変種ごとの比較の図、今の事象の行き先、行き先ごとの事象のチャート（学習用、乱数シード固定）。
        チャートの成果は描画用に計算し直し、テーブルの値と一致することを確かめる。
"""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from common import EXT_HORIZON, RESULTS, ROOT, SEED, SL_EXTRA_ATR, SPREAD, WORK, events_path

from breakout.data import load_bars
from breakout.features import atr_window

HERE = Path(__file__).resolve().parent
PAD = 10
PER_DIR = 3
SHOW = {"k0.3_inner": 0.3, "k0.5_inner": 0.5, "k1.0_inner": 1.0, "k0.1_outer": 0.1}


def fixed_levels(bars, b, d, A_f):
    """固定の ±1×ATR(形成時間) の線（bid 換算）と、先に届いた足・種類。"""
    x = bars[b]
    if d == 1:
        entry = x["c"] + SPREAD
        lv = dict(entry=entry, up=entry + A_f, dn=entry - A_f)
        dn_hit, up_hit = (lambda y: y["l"] <= lv["dn"]), (lambda y: y["h"] >= lv["up"])
    else:
        entry = x["c"]
        lv = dict(entry=entry, up=entry - A_f - SPREAD, dn=entry + A_f - SPREAD)
        dn_hit, up_hit = (lambda y: y["h"] + SPREAD >= entry + A_f), (lambda y: y["l"] + SPREAD <= entry - A_f)
    for i in range(b + 1, min(len(bars), b + 1 + EXT_HORIZON)):
        if dn_hit(bars[i]):
            return lv, i, "lose"
        if up_hit(bars[i]):
            return lv, i, "win"
    return lv, None, "none"


def main():
    bars = load_bars()
    t = pd.read_csv(WORK / "variants.csv")
    mp = pd.read_csv(WORK / "mapping.csv")
    base_ev = {e["b"]: e for e in json.loads(events_path(0.1).read_text())["events"]}
    var_ev = {k: {e["b"]: e for e in json.loads(events_path(k).read_text())["events"]} for k in (0.3, 0.5, 1.0)}
    base_rows = t[t["variant"] == "k0.1_inner"].set_index("b")
    rng = np.random.default_rng(SEED)
    items = []
    for v, k in SHOW.items():
        sub = mp[mp["variant"] == v]
        for kind in ("same", "delayed", "dropped"):
            for dr in ("long", "short"):
                pool = sub[(sub["kind"] == kind) & sub["b"].map(lambda b: base_ev[b]["dir"] == dr)]
                if len(pool) == 0:
                    continue
                pick = pool.loc[rng.choice(pool.index, min(PER_DIR, len(pool)), replace=False)].sort_values("b")
                for _, m in pick.iterrows():
                    e = base_ev[int(m["b"])]
                    d = 1 if dr == "long" else -1
                    b0 = e["b"]
                    lv0, h0, k0 = fixed_levels(bars, b0, d, base_rows.loc[b0, "a_f"])
                    assert int(k0 == "win") == int(base_rows.loc[b0, "fx_win"]), f"成果の再計算が一致しない b={b0}"
                    new = None
                    if kind == "delayed":
                        b1 = int(m["b_new"])
                        src = var_ev[k][b1] if k in var_ev else base_ev[b1]
                        a_f1 = atr_window(bars, src["first_react"], b1 - 1)
                        lv1, h1, k1 = fixed_levels(bars, b1, d, a_f1)
                        row1 = t[(t["variant"] == v) & (t["b"] == b1)].iloc[0]
                        assert int(k1 == "win") == int(row1["fx_win"]), f"成果の再計算が一致しない b={b1}"
                        new = dict(brk=b1, lv=lv1, hit=h1, kind=k1, pen=float(row1["pen_atr"]))
                    s = e["first_react"] - PAD
                    end = min(len(bars), max(b0, new["brk"] if new else b0) + 1 + EXT_HORIZON)
                    win = bars[s:end]
                    edge = e["zone_top"] if d == 1 else e["zone_bot"]
                    rel = lambda i: None if i is None else i - s
                    outer = (max if d == 1 else min)(r["price"] for r in e["reactions"])
                    items.append(dict(
                        variant=v, kind=kind, dir=dr, time=e["time_utc"], t=[y["t"] for y in win],
                        o=[y["o"] for y in win], h=[y["h"] for y in win], l=[y["l"] for y in win], c=[y["c"] for y in win],
                        zone=[e["zone_bot"], e["zone_top"]], reacts=[dict(i=r["bar"] - s, p=r["price"]) for r in e["reactions"]],
                        thr=edge + d * k * e["atr"], thr01=edge + d * 0.1 * e["atr"], outer=outer if v.endswith("outer") else None,
                        b0=dict(brk=rel(b0), lv={a: round(x, 3) for a, x in lv0.items()}, hit=rel(h0), kind=k0,
                                pen=float(base_rows.loc[b0, "pen_atr"])),
                        b1=None if new is None else dict(brk=rel(new["brk"]), lv={a: round(x, 3) for a, x in new["lv"].items()},
                                                         hit=rel(new["hit"]), kind=new["kind"], pen=new["pen"]),
                    ))
    res = json.loads((RESULTS / "compare.json").read_text())
    css = re.search(r"<style>(.*?)</style>", (ROOT / "studies/02-rp002-breakbar-shape/pipeline/page_template.html").read_text(), re.S).group(1)
    html = (HERE / "page_template.html").read_text().replace("/*CSS*/", css)
    html = html.replace("/*DATA*/null", json.dumps(dict(items=items, res=res), ensure_ascii=False, separators=(",", ":")))
    (RESULTS / "break_page.html").write_text(html)
    print(f"{RESULTS / 'break_page.html'}: チャート {len(items)}件、{len(html) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
