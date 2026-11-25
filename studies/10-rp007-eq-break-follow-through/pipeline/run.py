"""RP-007：1h EQ ブレイクの続きを、条件ごとに数える（studies/10-rp007-eq-break-follow-through/plan.md）。

使い方: python3 studies/10-rp007-eq-break-follow-through/pipeline/run.py
出力: studies/10-rp007-eq-break-follow-through/results/conditions.md（全区切りの表）、studies/10-rp007-eq-break-follow-through/results/events.csv（事象ごとの条件と成果）

- 事象：手法 v1.7 の確定ブレイク（eqlevel.detect の既定）。探索期間だけ（split_of、成果の観測 25本）。
- Y1：終値から +1A と −1A のどちらに先に届くか（24本以内、1h の高値・安値。同じ足で両方・どちらにも届かないは除く）。
- Y2：+2A が −1A より先か。
- 区間：日単位ブートストラップ 95%（2,000回、シード 20261117）。
"""
import csv
import datetime as dt
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqlevel as E  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

SEED = 20261117
HZ = 24
OUT = ROOT / "studies/10-rp007-eq-break-follow-through/results"


def first(H, L, C, b, d, up_k, dn_k, A):
    """+up_k·A と −dn_k·A のどちらに先に届くか。1＝上、0＝下、None＝同じ足で両方か、HZ 本以内に届かない。"""
    up, dn = C[b] + d * up_k * A, C[b] - d * dn_k * A
    for q in range(b + 1, min(b + 1 + HZ, len(C))):
        u = H[q] >= up if d == 1 else L[q] <= up
        w = L[q] <= dn if d == 1 else H[q] >= dn
        if u and w:
            return None
        if u:
            return 1
        if w:
            return 0
    return None


def era(t):
    y = dt.datetime.fromtimestamp(t, dt.timezone.utc).year
    return "発見 2015〜2018" if y <= 2018 else ("再現 2019〜2022" if y <= 2022 else "第3 2025〜2026")


def bins(e, bars, H, L, O, C, atr, med):
    b, d = e["b"], 1 if e["dir"] == "long" else -1
    A = e["atr"]
    hr = dt.datetime.fromtimestamp(bars[b]["t"] + 3600, dt.timezone.utc).hour
    rng_ = H[b] - L[b]
    pos = (C[b] - L[b]) / rng_ if rng_ > 0 else 0.5
    if d == -1:
        pos = 1 - pos
    pre = H[b - 6:b].max() - L[b - 6:b].min()
    vr = A / med[b] if med[b] else 1.0
    return {
        "F1 20日の流れ": "同じ" if d * (C[b] - C[b - 480]) > 0 else "逆",
        "F2 5日の流れ": "同じ" if d * (C[b] - C[b - 120]) > 0 else "逆",
        "F3 確定の時刻（UTC）": "0〜6時" if hr < 7 else ("7〜11時" if hr < 12 else ("12〜16時" if hr < 17 else "17〜23時")),
        "F4 訪問の数": "1" if e["touches"] == 1 else ("2" if e["touches"] == 2 else "3以上"),
        "F5 形成の本数": "24本以下" if e["span"] <= 24 else ("25〜72本" if e["span"] <= 72 else "73本以上"),
        "F6 ブレイク足の値幅÷A": "1未満" if rng_ / A < 1 else ("1〜2" if rng_ / A < 2 else "2以上"),
        "F7 抜けた幅÷A": (lambda x: "0.5未満" if x < 0.5 else ("0.5〜1" if x < 1 else "1以上"))(d * (C[b] - e["L"]) / A),
        "F8 終値の位置": "端から3割以内" if pos >= 0.7 else "それ以外",
        "F9 ボラティリティ": "0.8未満" if vr < 0.8 else ("0.8〜1.25" if vr <= 1.25 else "1.25超"),
        "F10 ブレイク前の縮み": "1.5未満" if pre / A < 1.5 else ("1.5〜3" if pre / A < 3 else "3以上"),
    }


ORDER = {
    "F1 20日の流れ": ["同じ", "逆"], "F2 5日の流れ": ["同じ", "逆"],
    "F3 確定の時刻（UTC）": ["0〜6時", "7〜11時", "12〜16時", "17〜23時"], "F4 訪問の数": ["1", "2", "3以上"],
    "F5 形成の本数": ["24本以下", "25〜72本", "73本以上"], "F6 ブレイク足の値幅÷A": ["1未満", "1〜2", "2以上"],
    "F7 抜けた幅÷A": ["0.5未満", "0.5〜1", "1以上"], "F8 終値の位置": ["端から3割以内", "それ以外"],
    "F9 ボラティリティ": ["0.8未満", "0.8〜1.25", "1.25超"], "F10 ブレイク前の縮み": ["1.5未満", "1.5〜3", "3以上"],
}


def boot_p(y, days, rng, n=2000):
    y = np.asarray(y, float)
    u = sorted(set(days))
    ix = {d: i for i, d in enumerate(u)}
    s, c = np.zeros(len(u)), np.zeros(len(u))
    for v, d in zip(y, days):
        s[ix[d]] += v
        c[ix[d]] += 1
    pk = rng.integers(0, len(u), (n, len(u)))
    return np.percentile(s[pk].sum(1) / np.maximum(c[pk].sum(1), 1), [2.5, 97.5])


def main():
    rng = np.random.default_rng(SEED)
    rows = []
    base = []
    for sym in ("XAUUSD", "EURUSD"):
        bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
        atr = atr_series(bars)
        H, L, O, C = (np.array([x[k] for x in bars]) for k in "hloc")
        a = np.array([x if x else np.nan for x in atr])
        med = np.full(len(a), np.nan)
        for i in range(600, len(a)):
            med[i] = np.nanmedian(a[i - 500:i])
        ev, _ = E.detect(bars)
        for e in ev:
            b = e["b"]
            if b < 600 or split_of(bars, b, HZ + 1) != "explore":
                continue
            d = 1 if e["dir"] == "long" else -1
            y1 = first(H, L, C, b, d, 1, 1, e["atr"])
            y2 = first(H, L, C, b, d, 2, 1, e["atr"])
            r = dict(sym=sym, t=bars[b]["t"], era=era(bars[b]["t"]), dir=e["dir"], y1=y1, y2=y2,
                     day=sym + dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc).strftime("%Y-%m-%d"))
            r.update(bins(e, bars, H, L, O, C, atr, med))
            rows.append(r)
        # 比べる相手：ランダムな足（ランダムな向き／20日の流れの向き）
        idx = [b for b in range(600, len(bars) - HZ - 2) if atr[b - 1] and split_of(bars, b, HZ + 1) == "explore"]
        for b in rng.choice(idx, 5000, replace=False):
            dr = int(rng.choice([1, -1]))
            dt_ = 1 if C[b] - C[b - 480] > 0 else -1
            base.append(dict(sym=sym, era=era(bars[b]["t"]), y_rand=first(H, L, C, b, dr, 1, 1, atr[b - 1]),
                             y_trend=first(H, L, C, b, dt_, 1, 1, atr[b - 1]),
                             day=sym + dt.datetime.fromtimestamp(bars[b]["t"], dt.timezone.utc).strftime("%Y-%m-%d")))
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "events.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    eras = ["発見 2015〜2018", "再現 2019〜2022", "第3 2025〜2026"]

    def cell(sub, key="y1"):
        v = [r for r in sub if r[key] is not None]
        if not v:
            return "—", None, 0
        y = [r[key] for r in v]
        return f"{np.mean(y):.1%}（{len(y)}）", np.mean(y), len(y)

    def pooled(sub, key="y1"):
        v = [r for r in sub if r[key] is not None and r["era"] != "第3 2025〜2026"]
        if not v:
            return "—", None, 0
        y = [r[key] for r in v]
        lo, hi = boot_p(y, [r["day"] for r in v], rng)
        return f"{np.mean(y):.1%}（{lo:.1%}〜{hi:.1%}、{len(y)}）", lo, len(y)

    L = ["# RP-007：1h EQ ブレイクの続き（条件ごと）", "",
         "Y1＝終値から +1A が −1A より先に届いた割合（続きがなければ 50%）。かっこ内は件数。区間は日単位ブートストラップ 95%（2,000回）。",
         "Y2＝+2A が −1A より先（続きがなければ約 33%）。XAUUSD・EURUSD を合わせた数字。探索期間のみ。", "",
         "**候補の基準**（計画 §5）：発見と再現の両方で Y1 ≥ 53%、2015〜2022 の区間の下限 > 50%、2015〜2022 で 300件以上。", ""]
    allv = rows
    L += ["## 全体と比べる相手", "", "| | 発見 2015〜2018 | 再現 2019〜2022 | 2015〜2022（区間） | 第3 2025〜2026 |", "|---|---|---|---|---|"]
    L.append("| EQ ブレイク（すべて） | " + " | ".join(cell([r for r in allv if r["era"] == e_])[0] for e_ in eras[:2])
             + f" | {pooled(allv)[0]} | {cell([r for r in allv if r['era'] == eras[2]])[0]} |")
    for key, nm in (("y_rand", "ランダムな足・ランダムな向き"), ("y_trend", "ランダムな足・20日の流れの向き")):
        L.append(f"| {nm} | " + " | ".join(cell([r for r in base if r["era"] == e_], key)[0] for e_ in eras[:2])
                 + f" | {pooled(base, key)[0]} | {cell([r for r in base if r['era'] == eras[2]], key)[0]} |")
    L.append("")
    cands = []
    for f_, vals in ORDER.items():
        L += [f"## {f_}", "", "| 区切り | 発見 2015〜2018 | 再現 2019〜2022 | 2015〜2022（区間） | 第3 2025〜2026 | Y2（2015〜2022） | 候補 |",
              "|---|---|---|---|---|---|---|"]
        for v in vals:
            sub = [r for r in allv if r[f_] == v]
            c1, p1, _ = cell([r for r in sub if r["era"] == eras[0]])
            c2, p2, _ = cell([r for r in sub if r["era"] == eras[1]])
            cp, lo, n = pooled(sub)
            c3 = cell([r for r in sub if r["era"] == eras[2]])[0]
            y2 = pooled(sub, "y2")[0]
            ok = p1 is not None and p2 is not None and p1 >= 0.53 and p2 >= 0.53 and lo is not None and lo > 0.5 and n >= 300
            if ok:
                cands.append(f"{f_}：{v}")
            L.append(f"| {v} | {c1} | {c2} | {cp} | {c3} | {y2} | {'**候補**' if ok else ''} |")
        L.append("")
    L += ["## 候補", "", ("- " + "\n- ".join(cands)) if cands else "基準を満たす区切りはなかった。", ""]
    # 銘柄ごと（全体）
    L += ["## 銘柄ごとの全体", "", "| 銘柄 | 発見 | 再現 | 2015〜2022（区間） | 第3 |", "|---|---|---|---|---|"]
    for sym in ("XAUUSD", "EURUSD"):
        sub = [r for r in allv if r["sym"] == sym]
        L.append(f"| {sym} | " + " | ".join(cell([r for r in sub if r["era"] == e_])[0] for e_ in eras[:2])
                 + f" | {pooled(sub)[0]} | {cell([r for r in sub if r['era'] == eras[2]])[0]} |")
    (OUT / "conditions.md").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
