"""RP-010 の確認期間での検定（事前登録：studies/13-rp010-1h-break-bias/protocol.md）。

確認期間のファイル（run.py --split confirm）を読み、protocol.md §4 の主の検定（H1 → H2 の固定順序）と §5 の副の見方を出す。
--split explore で回すと、同じ計算を探索期間に当てる（コードの確認用。探索期間の数字が analyze.py と一致すること）。
出力：studies/13-rp010-1h-break-bias/results/confirm.md（--split explore のときは work/rp010/confirm_dryrun_explore.md）
"""
import argparse
import datetime as dt
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from analyze import boot_diff, fmt  # noqa: E402

SYMS = ["XAUUSD", "EURUSD", "SPXUSD"]
CUTS = np.array([0.53998, 0.9354, 1.39936, 2.1356])   # C2 の層の境目：探索期間の T の x_body の五分位（protocol.md §3 で固定）
SEED = 20261206
NB_MAIN = 10000                                        # 主の検定のブートストラップの回数
EXPLORE_EST = {"d0": 0.0248, "d2": 0.0224}             # 探索期間の点推定（protocol.md §5 S8 の一貫性の確認に使う）


def load(split):
    sfx = "" if split == "explore" else "_" + split
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp010/bars_{s}{sfx}.csv.gz")) for s in SYMS], ignore_index=True)
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d["split"] = split
    return d


def p_one_sided(r):
    """ブートストラップの差のうち 0 以下の割合（片側 p のおおよそ）。"""
    return float((r["bs"] <= 0).mean())


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="confirm", choices=["confirm", "explore"])
    a = ap.parse_args()
    d = load(a.split)
    rng = np.random.default_rng(SEED)
    T, N = d[d.r6 == 1], d[d.r6 == 0]
    C0, C2, C3 = N, N[N.prev_up == 1], N[N.don20 == 1]
    period = "確認期間（2023-01-01〜2024-12-31。XAUUSD は 2023-04-01 から。観測が区分の境界をまたぐ足は除く）" if a.split == "confirm" else "探索期間（コードの確認用の空回し）"
    L = [f"# RP-010 の確認期間での検定（{'本番' if a.split == 'confirm' else '空回し：探索期間'}）", "",
         f"作成：{dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')}。事前登録：`studies/13-rp010-1h-break-bias/protocol.md`。",
         f"期間：{period}。銘柄：XAUUSD・EURUSD・SPXUSD。", "",
         "## 1. 件数", "", "| 銘柄 | T（R6 のブレイク） | Y1 のある T | C0 | C2 |", "|---|---|---|---|---|"]
    for s in SYMS + ["合計"]:
        m = (d.sym == s) | (s == "合計")
        L.append(f"| {s} | {int((m & (d.r6 == 1)).sum()):,} | {int((m & (d.r6 == 1) & d.y1.notna()).sum()):,} | "
                 f"{int((m & (d.r6 == 0)).sum()):,} | {int((m & (d.r6 == 0) & (d.prev_up == 1)).sum()):,} |")

    r0 = boot_diff(T, C0, "y1", rng, None, NB_MAIN)
    r2 = boot_diff(T, C2, "y1", rng, CUTS, NB_MAIN)
    h1 = r0["ci95"][0] > 0
    h2 = h1 and r2["ci95"][0] > 0
    L += ["", "## 2. 主の検定（protocol.md §4：H1 を先に検定し、H1 が通ったときだけ H2 を検定する。どちらも片側 2.5%＝両側 95% 区間の下限 > 0）", "",
          "| 仮説 | T | 対照 | 差 | 95% 区間 | 片側 p（ブートストラップ） | 判定 |", "|---|---|---|---|---|---|---|",
          f"| H1：Δ0＝T − C0 > 0 | {fmt(r0, 'y1')} | {p_one_sided(r0):.4f} | {'**通る**' if h1 else '通らない'} |",
          f"| H2：Δ2＝T − C2 > 0 | {fmt(r2, 'y1')} | {p_one_sided(r2):.4f} | "
          + ("**通る**" if h2 else ("通らない" if h1 else "検定しない（H1 が通らないため。数字は参考）")) + " |"]

    L += ["", "## 3. 副の見方（protocol.md §5。判定には使わない）", "", "| 記号 | 見方 | T | 対照 | 差 | 95% 区間 |", "|---|---|---|---|---|---|"]
    for y in ("y2", "r24"):
        for cn, C, cu in (("C0", C0, None), ("C2", C2, CUTS)):
            L.append(f"| S1・S2 | {y} 対 {cn} | {fmt(boot_diff(T, C, y, rng, cu), y)} |")
    L.append(f"| S3 | y1 対 C3（ふつうの20本ブレイク） | {fmt(boot_diff(T, C3, 'y1', rng), 'y1')} |")
    for s in SYMS:
        m = d.sym == s
        for cn, cond, cu in (("C0", d.r6 == 0, None), ("C2", (d.r6 == 0) & (d.prev_up == 1), CUTS)):
            L.append(f"| S4 | {s} y1 対 {cn} | {fmt(boot_diff(d[m & (d.r6 == 1)], d[m & cond], 'y1', rng, cu), 'y1')} |")
    m = d.nyblk == 0
    for cn, cond, cu in (("C0", d.r6 == 0, None), ("C2", (d.r6 == 0) & (d.prev_up == 1), CUTS)):
        L.append(f"| S5 | NY 12〜17時の確定を除く y1 対 {cn} | {fmt(boot_diff(d[m & (d.r6 == 1)], d[m & cond], 'y1', rng, cu), 'y1')} |")
    from robust import resolve                     # 同じ足で ±1A の両方：1分足で決める（S6）
    d["y1_r1"] = d["y1"]
    for s in SYMS:
        miss = d[(d.sym == s) & d.y1.isna()]
        res = resolve(s, list(zip(miss.b, miss.dir)))
        d.loc[miss.index, "y1_r1"] = [res[(b, k)][1] for b, k in zip(miss.b, miss.dir)]
    T, N = d[d.r6 == 1], d[d.r6 == 0]
    for cn, C, cu in (("C0", N, None), ("C2", N[N.prev_up == 1], CUTS)):
        L.append(f"| S6 | 両方に届いた足を1分足で決めた y1 対 {cn} | {fmt(boot_diff(T, C, 'y1_r1', rng, cu), 'y1')} |")
    T7, N7 = d[d.v17 == 1], d[d.v17 == 0]
    L.append(f"| S9 | v1.7 の検出 y1 対 C0 | {fmt(boot_diff(T7, N7, 'y1', rng), 'y1')} |")
    if a.split == "confirm":
        e = load("explore")
        both = pd.concat([e, d.drop(columns=["y1_r1"])], ignore_index=True)
        Tb, Nb = both[both.r6 == 1], both[both.r6 == 0]
        L.append(f"| S7 | 探索＋確認を合わせた y1 対 C0（記述だけ） | {fmt(boot_diff(Tb, Nb, 'y1', rng), 'y1')} |")
        L.append(f"| S7 | 探索＋確認を合わせた y1 対 C2（記述だけ） | {fmt(boot_diff(Tb, Nb[Nb.prev_up == 1], 'y1', rng, CUTS), 'y1')} |")
    L += ["", "S8（一貫性）：探索期間の点推定 Δ0 +2.5pt・Δ2 +2.2pt が、確認期間の 95% 区間に入るか："
          + f"Δ0 {'入る' if r0['ci95'][0] <= EXPLORE_EST['d0'] <= r0['ci95'][1] else '入らない'}、"
          + f"Δ2 {'入る' if r2['ci95'][0] <= EXPLORE_EST['d2'] <= r2['ci95'][1] else '入らない'}。"]
    out = (ROOT / "studies/13-rp010-1h-break-bias/results/confirm.md") if a.split == "confirm" else (ROOT / "work/rp010/confirm_dryrun_explore.md")
    out.write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
