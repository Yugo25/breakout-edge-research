"""第8.6版の候補の執行に「含み益が +x R に届いたら SL を建値に移す」を足し、x を比べる（探索期間のみ）。

本人の運用（2026-11-11）：+0.8R くらい進んだら SL を建値に動かしておく。
- 事象：第8.6版の候補（第8.4版の確定ブレイクのうち、刈り取りなし・中抜けでない）。XAUUSD・EURUSD（Dukascopy）
- 執行：v86.exec_trade の主の形（1h ブレイク足の高値の実体抜け・2時間・否定で見送り・TP 左の山〔なければ 2R〕）
- SL：主の形（抜けの起点、下限 0.6ATR）と、1h ブレイク足の端の2通り
- 建値：その5分足の高値（売りは安値。出口の価格で測る）が 入値 + x×R に届いたら、次の5分足から SL を入値に移す。
  同じ足で SL と TP の両方に触れたら SL（これまでと同じ）。x＝なし・0.3〜1.5（0.1刻み）・2.0
- 過剰な最適化を避けるため、探索期間を前半（2015〜2018年）と後半（2019〜2022年・2025〜2026年）に分け、
  前半でいちばん良い x を選び、後半でその x の成績を見る。差は事象ごとの対（同じ取引で、建値なしとの差）で測る。

使い方: python3 studies/06-aoi-v8-detection/pipeline/v86_be.py
出力:   studies/06-aoi-v8-detection/results/v86_be/summary.out、grid.csv
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v86  # noqa: E402
import v86_test as VT  # noqa: E402

OUT = VT.ROOT / "studies/06-aoi-v8-detection/results/v86_be"
BES = [None] + [round(x, 1) for x in np.arange(0.3, 1.51, 0.1)] + [2.0]
SLS = {"起点（主の形）": {}, "1h ブレイク足の端": dict(min_r=99.0)}
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def paired_ci(d, dates, rng, b=VT.B):
    """事象ごとの差 d を日単位でブートストラップした平均の 95% 区間。"""
    return VT.boot_ci(d, dates, rng, b)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(VT.SEED)
    data = {}
    for sym in VT.SPREADS:
        bars, E = VT.build(sym)
        E = E[E.grp == "AOI"].copy()
        E[["sweep", "blank_mid"]] = E[["sweep", "blank_mid"]].astype(bool)
        E = E[~E.sweep & ~E.blank_mid]
        data[sym] = (bars, E, VT.M5(sym))
    rows = []
    for sname, sover in SLS.items():
        for be in BES:
            p = dict(v86.P86, be=be, **sover)
            for sym, (bars, E, m5) in data.items():
                pivs = {1: v86.swing_highs(m5.h, p["tp_piv"]), -1: v86.swing_highs(-m5.l, p["tp_piv"])}
                r1 = VT.run(sym, bars, E, m5, pivs, p, VT.SPREADS[sym])
                r0 = VT.run(sym, bars, E, m5, pivs, p, 0.0)
                X = E[["sym", "b", "t"]].join(r1[r1.skip == ""][["net", "res", "mfe", "rr", "r_atr"]], how="inner")
                X["net0"] = r0.net.reindex(X.index)
                X["sl"], X["be"] = sname, -1.0 if be is None else be
                rows.append(X)
    G = pd.concat(rows, ignore_index=True)
    G["date"] = pd.to_datetime(G.t, unit="s", utc=True).dt.strftime("%Y-%m-%d")
    G["year"] = G.date.str[:4].astype(int)
    G["half"] = np.where(G.year <= 2018, "前半", "後半")
    G.to_csv(OUT / "trades.csv.gz", index=False, float_format="%.6g")

    say("# 建値（BE）に移す点の検証（第8.6版の候補、探索期間、XAUUSD・EURUSD、Dukascopy）")
    say("建値：5分足の高値（売りは安値）が 入値 + x×R に届いたら、次の足から SL を入値に。x＝−1 は建値なし。")
    say("差は、同じ取引の「建値なし」との差（事象ごとの対）。区間は日単位のブートストラップ 95%。")
    srow = []
    for sname in SLS:
        say(f"\n## SL：{sname}")
        base = G[(G.sl == sname) & (G.be < 0)].set_index(["sym", "b"])
        say("| x | 取引 | TP | 建値 | SL | 期限 | コストなし | コスト込み（区間） | 建値なしとの差（区間） | 前半の差 | 後半の差 |")
        say("|---|---|---|---|---|---|---|---|---|---|---|")
        for be, g in G[G.sl == sname].groupby("be"):
            g2 = g.set_index(["sym", "b"])
            d = (g2.net - base.net.reindex(g2.index)).to_numpy()
            lo, hi = VT.boot_ci(g.net.to_numpy(), g.date.to_numpy(), rng)
            dlo, dhi = paired_ci(d, g.date.to_numpy(), rng) if be >= 0 else (0.0, 0.0)
            hv = {h: (g2.net - base.net.reindex(g2.index))[g2.half == h].mean() for h in ("前半", "後半")}
            rc = g.res.value_counts()
            n = len(g)
            say(f"| {'なし' if be < 0 else f'{be:.1f}'} | {n:,} | {rc.get('TP', 0) / n:.1%} | {rc.get('BE', 0) / n:.1%} | {rc.get('SL', 0) / n:.1%} | "
                f"{rc.get('期限', 0) / n:.1%} | {g.net0.mean():+.3f} | {g.net.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}） | "
                f"{d.mean():+.3f}（{dlo:+.3f}〜{dhi:+.3f}） | {hv['前半']:+.3f} | {hv['後半']:+.3f} |")
            srow.append(dict(sl=sname, be=be, trades=n, tp=rc.get("TP", 0) / n, be_rate=rc.get("BE", 0) / n,
                             sl_rate=rc.get("SL", 0) / n, gross=g.net0.mean(), net=g.net.mean(), lo=lo, hi=hi,
                             diff=d.mean(), dlo=dlo, dhi=dhi, diff_first=hv["前半"], diff_second=hv["後半"],
                             net_first=g[g.half == "前半"].net.mean(), net_second=g[g.half == "後半"].net.mean()))
        S = pd.DataFrame(srow)
        S1 = S[(S.sl == sname) & (S.be >= 0)]
        best = S1.loc[S1.diff_first.idxmax()]
        b08 = S1[np.isclose(S1.be, 0.8)].iloc[0]
        say(f"\n- 前半（2015〜2018年）でいちばん良い x：{best.be:.1f}（前半の差 {best.diff_first:+.3f}）→ 後半の差 {best.diff_second:+.3f}、"
            f"後半のコスト込み {best.net_second:+.3f}（建値なし {S[(S.sl == sname) & (S.be < 0)].net_second.iloc[0]:+.3f}）")
        say(f"- 本人の x＝0.8：差 {b08['diff']:+.3f}（{b08.dlo:+.3f}〜{b08.dhi:+.3f}）、前半 {b08.diff_first:+.3f}・後半 {b08.diff_second:+.3f}")
        # 届いた取引の行方：+x R に届いた取引のうち、建値なしなら最終的に何になったか
        for x in (0.5, 0.8, 1.0):
            reach = base[base.mfe >= x]
            say(f"- 建値なしで +{x:.1f}R に届いた取引 {len(reach):,}件（{len(reach) / len(base):.0%}）の行方：TP {np.mean(reach.res == 'TP'):.0%}・"
                f"SL {np.mean(reach.res == 'SL'):.0%}・期限 {np.mean(reach.res == '期限'):.0%}")
    pd.DataFrame(srow).to_csv(OUT / "grid.csv", index=False, float_format="%.4g")
    for sym in VT.SPREADS:
        g = G[(G.sym == sym) & (G.sl == "起点（主の形）")]
        b0 = g[g.be < 0].net.mean()
        say(f"\n- {sym}（SL 起点）：建値なし {b0:+.3f}、x＝0.8 {g[np.isclose(g.be, 0.8)].net.mean():+.3f}、x＝1.0 {g[np.isclose(g.be, 1.0)].net.mean():+.3f}")
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
