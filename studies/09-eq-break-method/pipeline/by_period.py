"""探索期間の取引（trades_1m.csv）を、年・銘柄・向きに分けて集計する。2015〜2022年の1分足を加えたとき（2026-11-17）に作った。

使い方: python3 studies/09-eq-break-method/pipeline/by_period.py [--trades studies/09-eq-break-method/results/trades_1m.csv] [--name by_period_1m]
出力: studies/09-eq-break-method/results/<name>.md

- 平均 Net R の区間は日単位ブートストラップ 95%（2,000回、シード固定）。run.py と同じ。
- コスト：spread_r（スプレッドが R に占める割合）の平均も出す。Net R ＋ spread_r が、スプレッドを払う前のおおよその成績。
- 確認期間・保留期間の取引は trades_1m.csv に入っていない（run.py が探索期間だけを書き出す）。
"""
import argparse
import csv
from collections import defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SEED = 20261117


def boot(x, days, rng, n=2000):
    u = sorted(set(days))
    ix = {d: i for i, d in enumerate(u)}
    s = np.zeros(len(u))
    c = np.zeros(len(u))
    for v, d in zip(x, days):
        s[ix[d]] += v
        c[ix[d]] += 1
    pick = rng.integers(0, len(u), (n, len(u)))
    m = s[pick].sum(1) / c[pick].sum(1)
    return np.percentile(m, [2.5, 97.5])


def row(name, rs, rng):
    if not rs:
        return f"| {name} | 0 | | | | | |"
    x = np.array([float(r["net"]) for r in rs])
    sp = np.array([float(r["spread_r"]) for r in rs])
    lo, hi = boot(x, [r["sym"] + r["t0"][:10] for r in rs], rng)
    tp = sum(r["res"] == "TP" for r in rs)
    sl = sum(r["res"] == "SL" for r in rs)
    be = sum(r["res"] == "BE" for r in rs)
    return (f"| {name} | {len(x)} | {tp}/{sl}/{be} | {x.mean():+.3f}R（{lo:+.3f}〜{hi:+.3f}） | {x.sum():+.1f}R "
            f"| {sp.mean():.3f} | {(x + sp).mean():+.3f}R |")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trades", default=str(ROOT / "studies/09-eq-break-method/results/trades_1m.csv"))
    ap.add_argument("--name", default="by_period_1m")
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    with open(a.trades) as f:
        rows = [r for r in csv.DictReader(f) if not r["skip"]]
    head = "| 区分 | 取引 | TP/SL/BE | 平均 Net R（95% 区間） | 合計 | スプレッド／R の平均 | スプレッドを払う前（おおよそ） |"
    sep = "|---|---|---|---|---|---|---|"
    L = ["# 探索期間の取引：年・銘柄・向きごと（下位足 1m）", "",
         f"元の記録：`{Path(a.trades).resolve().relative_to(ROOT)}`。区間は日単位ブートストラップ 95%（2,000回、シード固定）。"
         "2023〜2024年（確認期間）と 2026-05〜08（保留期間）は含まない。", ""]
    era = lambda r: "2015〜2022" if r["t0"] < "2023" else "2025〜2026"  # noqa: E731
    for sym in ("XAUUSD", "EURUSD", None):
        rs = [r for r in rows if sym is None or r["sym"] == sym]
        L += [f"## {sym or 'XAUUSD＋EURUSD'}", "", head, sep]
        for e in ("2015〜2022", "2025〜2026"):
            L.append(row(f"**{e}**", [r for r in rs if era(r) == e], rng))
        by = defaultdict(list)
        for r in rs:
            by[r["t0"][:4]].append(r)
        for y in sorted(by):
            L.append(row(y, by[y], rng))
        for e in ("2015〜2022", "2025〜2026"):
            for d in ("long", "short"):
                L.append(row(f"{e}・{'買い' if d == 'long' else '売り'}", [r for r in rs if era(r) == e and r["dir"] == d], rng))
        L.append("")
    out = ROOT / f"studies/09-eq-break-method/results/{a.name}.md"
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
