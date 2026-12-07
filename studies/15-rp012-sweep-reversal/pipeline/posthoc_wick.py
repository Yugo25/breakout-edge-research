"""RP-012 の事後の確認（計画にない。結果を見たあとに足した。判定には使わない）。

R6 の線は実体の端で引くので、2つのスイングのヒゲの先は線より外にあることがある。損切りはヒゲの先の外に置かれやすいので、
「線＋0.05A を越えた」だけでは、まだ損切りに届いていない事象が混ざる。そこで越えの基準をヒゲの先に変えて、同じ比べ方をする。
  ヒゲの先 W＝2つのスイングの足の高値の大きいほう（Equal Low なら安値の小さいほう）
  越え：成り立っている線について、高値が W＋0.05A を超えた最初の足 p
  戻り：A 案＝p〜p+3 に終値が線（実体の端）以下、B 案＝終値が W 以下
出力：work/rp012/wick_<sym>.csv.gz、results/posthoc_wick.md
"""
import gzip
import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars, load_ltf_columns  # noqa: E402
from breakout.splits import split_of  # noqa: E402
import run as RUN  # noqa: E402
import events as EV  # noqa: E402

_s = importlib.util.spec_from_file_location("rp010_an", ROOT / "studies/13-rp010-1h-break-bias/pipeline/analyze.py")
R10 = importlib.util.module_from_spec(_s)
_s.loader.exec_module(R10)

SYMS = RUN.SYMS
OUT = ROOT / "studies/15-rp012-sweep-reversal/results"


def wick_events(bars):
    H, L, C = (np.array([x[k] for x in bars], float) for k in "hlc")
    n = len(C)
    seen, rows = set(), []
    for x in RB.active_lines(bars):
        key = (x["dir"], round(x["L"], 8))
        if key in seen:
            continue
        s = 1 if x["dir"] == "long" else -1
        Hd, Cd = (H, C) if s == 1 else (-L, -C)
        Wd = max(Hd[x["s1"]], Hd[x["s2"]])
        b = x["b"]
        if not (x["atr"] > 0 and Hd[b] > Wd + EV.M_PEN * x["atr"]):
            continue
        seen.add(key)
        for var, lvl in (("A", s * x["L"]), ("B", Wd)):
            kind, q = EV._outcome(Cd, lvl, b, n)
            rows.append(dict(var=var, p=b, q=q, side=s, kind=kind, wext=round((Wd - s * x["L"]) / x["atr"], 4)))
    return pd.DataFrame(rows)


def main():
    frames = []
    for sym in SYMS:
        bars = load_bars(h1_path(sym))
        t = np.array([b["t"] for b in bars], float)
        H, L_, C = (np.array([b[k] for b in bars], float) for k in "hlc")
        A = np.full(len(C), np.nan)
        A[1:] = RB._atr(H, L_, C)[:-1]
        y1 = {d: RUN.R10.first_hit(H, L_, C, A, d, 1, 1) for d in (1, -1)}
        m = load_ltf_columns(sym, "1m")
        tmin = m["t"][0] + 86400 * 5
        ev = wick_events(bars)
        ok = np.array([21 <= q < len(C) - 26 and split_of(bars, q, 25) == "explore" and t[q] + 3600 >= tmin and A[q] > 0 for q in ev.q])
        ev = ev[ok].copy()
        ev["dir"] = np.where(ev.kind == "accept", ev.side, -ev.side)
        ev = ev.drop_duplicates(["var", "kind", "q", "dir"]).reset_index(drop=True)
        o = RUN.outcomes(m, t, A, ev.q.values, ev.dir.values, y1)
        ev = pd.concat([ev, pd.DataFrame(o)[["z_0.7_120_0", "y1", "m_120"]]], axis=1)
        ev["sym"] = sym
        ev["t"] = t[ev.q.values].astype(int)
        frames.append(ev)
    ev = pd.concat(frames, ignore_index=True)
    with gzip.open(ROOT / "work/rp012/wick_all.csv.gz", "wt") as fh:
        ev.to_csv(fh, index=False)
    ts = pd.to_datetime(ev["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    ev["week"] = ev["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    d = pd.concat([pd.read_csv(gzip.open(ROOT / f"work/rp012/out_{s}.csv.gz")) for s in SYMS], ignore_index=True)
    d = d[d.set == "C0"]
    ts = pd.to_datetime(d["t"] + 3600, unit="s")
    iso = ts.dt.isocalendar()
    d["week"] = d["sym"] + iso["year"].astype(str) + "-" + iso["week"].astype(str)
    rng = np.random.default_rng(20261207)
    Lines = ["# RP-012 の事後の確認：越えの基準をヒゲの先にした場合（計画にない。判定には使わない）", "",
             "R6 の線は実体の端で引くので、2つのスイングのヒゲの先は線より外にあることがある（中央値は下の表）。損切りがヒゲの先の外にあるなら、",
             "主の定義（線＋0.05A）の越えには、まだ損切りに届いていないものが混ざる。そこで、越え＝高値がヒゲの先＋0.05A を超えた最初の足、として同じ Z を測った。",
             "戻りの基準は2案：A＝終値が線（実体の端）の内側、B＝終値がヒゲの先の内側。C0 は主の分析と同じ。", "",
             f"ヒゲの先と線の差の中央値：{ev.wext.median():.3f}A（25〜75%：{ev.wext.quantile(.25):.3f}〜{ev.wext.quantile(.75):.3f}A）。", "",
             "| 案 | 事象 | 件数 | Z（±0.7A・120分） | 差 −C0 | 95% 区間 | 120分の平均の動き |", "|---|---|---|---|---|---|---|"]
    for var in ("A", "B"):
        for name, sel in (("刈り（ヒゲ＋失敗）", lambda x: x.kind != "accept"), ("定着（越えた向き）", lambda x: x.kind == "accept")):
            T = ev[(ev["var"] == var) & sel(ev)]
            r = R10.boot_diff(T, d, "z_0.7_120_0", rng, nb=2000)
            Lines.append(f"| {var} | {name} | {len(T):,} | {100 * r['mT']:.1f}%（{r['nT']:,}） | {100 * r['d']:+.1f}pt | "
                         f"{100 * r['ci95'][0]:+.1f}〜{100 * r['ci95'][1]:+.1f} | {T.m_120.mean():+.3f}A |")
    (OUT / "posthoc_wick.md").write_text("\n".join(Lines) + "\n")
    print("\n".join(Lines))


if __name__ == "__main__":
    main()
