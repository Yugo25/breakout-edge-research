"""第1.5・1.6・1.7版を、期間（2015〜2022 / 2025 / 2025〜2026）ごとに並べ、版どうしの差を出す。

使い方: python3 studies/09-eq-break-method/pipeline/version_eras.py
入力: trials/v15・trials/v16・studies/09-eq-break-method/results の trades_1m.csv（探索期間だけ）。出力: studies/09-eq-break-method/results/version_eras.md
差は、同じ日を引き直す日単位ブートストラップ 95% 区間（2,000回、シード固定）。
"""
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SRC = {"v1.5": "studies/09-eq-break-method/results/trials/v15/trades_1m.csv", "v1.6": "studies/09-eq-break-method/results/trials/v16/trades_1m.csv",
       "v1.7": "studies/09-eq-break-method/results/trades_1m.csv"}
ERAS = (("2015〜2022", lambda r: r["t0"] < "2023"), ("2025", lambda r: r["t0"].startswith("2025")),
        ("2025〜2026", lambda r: r["t0"] > "2025"))


def daysum(rows):
    s, c = defaultdict(float), defaultdict(int)
    for r in rows:
        d = r["sym"] + r["t0"][:10]
        s[d] += float(r["net"])
        c[d] += 1
    return s, c


def boot_mean(rows, rng):
    s, c = daysum(rows)
    u = sorted(s)
    S, C = np.array([s[d] for d in u]), np.array([c[d] for d in u])
    pk = rng.integers(0, len(u), (2000, len(u)))
    return S.sum() / C.sum(), np.percentile(S[pk].sum(1) / C[pk].sum(1), [2.5, 97.5])


def boot_diff(ra, rb, rng):
    sa, ca = daysum(ra)
    sb, cb = daysum(rb)
    u = sorted(set(sa) | set(sb))
    SA, CA = np.array([sa.get(d, 0.0) for d in u]), np.array([ca.get(d, 0) for d in u])
    SB, CB = np.array([sb.get(d, 0.0) for d in u]), np.array([cb.get(d, 0) for d in u])
    pk = rng.integers(0, len(u), (2000, len(u)))
    dd = SB[pk].sum(1) / CB[pk].sum(1) - SA[pk].sum(1) / CA[pk].sum(1)
    return SB.sum() / CB.sum() - SA.sum() / CA.sum(), np.percentile(dd, [2.5, 97.5])


def main():
    rng = np.random.default_rng(20261117)
    V = {}
    for v, p in SRC.items():
        with open(ROOT / p) as f:
            V[v] = [r for r in csv.DictReader(f) if not r["skip"]]
    L = ["# 第1.5・1.6・1.7版の期間ごとの比較（探索期間、1分足、Dukascopy）", "",
         "区間は日単位ブートストラップ 95%（2,000回、シード固定）。2023〜2024年（確認期間）と 2026-05〜08（保留期間）は含まない。", ""]
    for sym in ("XAUUSD＋EURUSD", "XAUUSD", "EURUSD"):
        pick = (lambda r: True) if "＋" in sym else (lambda r, s=sym: r["sym"] == s)
        L += [f"## {sym}", "", "| 期間 | " + " | ".join(V) + " |", "|---|" + "---|" * len(V)]
        for nm, flt in ERAS:
            cells = []
            for v in V:
                rows = [r for r in V[v] if pick(r) and flt(r)]
                m, (lo, hi) = boot_mean(rows, rng)
                cells.append(f"{len(rows)}・{m:+.3f}R（{lo:+.3f}〜{hi:+.3f}）")
            L.append(f"| {nm} | " + " | ".join(cells) + " |")
        L.append("")
    L += ["## 版どうしの差（XAUUSD＋EURUSD）", "", "| 期間 | v1.6 − v1.5 | v1.7 − v1.6 | v1.7 − v1.5 |", "|---|---|---|---|"]
    for nm, flt in ERAS:
        cells = []
        for a, b in (("v1.5", "v1.6"), ("v1.6", "v1.7"), ("v1.5", "v1.7")):
            d, (lo, hi) = boot_diff([r for r in V[a] if flt(r)], [r for r in V[b] if flt(r)], rng)
            cells.append(f"{d:+.3f}R（{lo:+.3f}〜{hi:+.3f}）")
        L.append(f"| {nm} | " + " | ".join(cells) + " |")
    out = ROOT / "studies/09-eq-break-method/results/version_eras.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
