"""1h足の確定ブレイクのあと、5分足の直近スイングハイを終値で抜けた足で入る形（探索期間のみ）。

2026-11-10 に別のセッションで検証した形（未公開の作業記録「entry-5m-swing-break」。結果は studies/06-aoi-v8-detection/results/entry_5m_swing/）を、
その定義から作り直したもの。元のコードはリポジトリに入っていなかった。

買い（上抜け）で書き、売りは上下を反転して同じ処理を通す。
  事象      ：第8.4版の候補の確定ブレイク（探索期間）。1h のブレイク足が閉じた時点から5分足を見る
  スイングハイ：高値が左 k 本のどれよりも高く、右 k 本のどれ以上でもある5分足。右 k 本が閉じてから使う
  きっかけ  ：ブレイク足が閉じたあと、5分足の終値が、その時点でいちばん新しい確定済みのスイングハイを上回った最初の足
              （前の5分足の終値は山以下。主の形：山はいつのものでもよい。待つのは確定から6時間まで。きっかけの前に 1h ブレイク足の安値を割ったら見送る）
  SL（起点）：スイングハイの次の足から、きっかけの足までの最安値
  エントリー：きっかけの足の終値で成行（買いは ask＝bid + スプレッド）。TP＝入値 + RR×R
  決済      ：同じ5分足で SL と TP の両方なら SL。期限はブレイク足の確定から24時間（最後の5分足の終値）

使い方: python3 studies/06-aoi-v8-detection/pipeline/entry_5m_swing.py      （diagnose_v84.py を XAUUSD・EURUSD で実行した後）
出力:   studies/06-aoi-v8-detection/results/entry_5m_swing/summary.out、trades.csv.gz
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402
from exec_5m import M5  # noqa: E402
from breakout.data import load_bars  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/entry_5m_swing"
SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008}
DIAG = {"XAUUSD": "v84_diag_events.csv", "EURUSD": "v84_diag_events_eurusd.csv"}
HORIZON_H = 24


def swing_highs(H, k):
    """各5分足が、左 k 本より高く右 k 本以上の山か（向きをそろえた高値 H）。"""
    n = len(H)
    ok = np.ones(n, bool)
    ok[:k] = False
    ok[n - k:] = False
    for i in range(1, k + 1):
        ok[k:n - k] &= H[k:n - k] > H[k - i:n - k - i]
        ok[k:n - k] &= H[k:n - k] >= H[k + i:n - k + i]
    return ok


def trade(m5, piv, tb, d, Lb, A, spread, k, rr=1.5, wait_h=6, after_only=False, negate=True, look=600):
    """1件の事象。tb：ブレイク足の始まり（UNIX秒）。Lb：向きをそろえたブレイク足の安値。返り値は dict または None（見送り）。"""
    H, L_, O, C = m5.al(d)
    adj = spread if d == 1 else 0.0          # 買いは ask で入る
    ex = 0.0 if d == 1 else -spread          # 売りは ask で出る（反転した値では −spread）
    j0 = int(np.searchsorted(m5.t, tb + 3600))
    jw = int(np.searchsorted(m5.t, tb + 3600 + wait_h * 3600))
    iend = int(np.searchsorted(m5.t, tb + 3600 * (HORIZON_H + 1)))
    if j0 >= iend - 1:
        return None
    lo_p = j0 if after_only else max(0, j0 - look)
    for j in range(j0, min(jw, iend - 1)):
        if negate and L_[j] < Lb:
            return dict(skip="否定")
        # 足 j の時点で確定している山：p + k <= j − 1
        hi_p = j - k
        cand = np.flatnonzero(piv[lo_p:hi_p]) if hi_p > lo_p else []
        if len(cand) == 0:
            continue
        p = lo_p + int(cand[-1])
        S = H[p]
        if C[j] > S and C[j - 1] <= S:           # 前の足の終値は山以下（下から上へ抜けた足）
            entry = C[j] + adj
            sl = L_[p + 1:j + 1].min()
            R = entry - sl
            if R <= 0:
                return dict(skip="リスク0")
            tp = entry + rr * R
            lo = L_[j + 1:iend] + ex
            hi = H[j + 1:iend] + ex
            i_sl = np.flatnonzero(lo <= sl)
            i_tp = np.flatnonzero(hi >= tp)
            a = i_sl[0] if len(i_sl) else 10 ** 9
            b = i_tp[0] if len(i_tp) else 10 ** 9
            if a == b == 10 ** 9:
                out, res = C[iend - 1] + ex, "期限"
            elif a <= b:
                out, res = min(sl, O[j + 1 + a] + ex), "SL"
            else:
                out, res = tp, "TP"
            return dict(skip="", j=j, p=p, entry=entry, sl=sl, tp=tp, R=R, r_atr=R / A, net=(out - entry) / R,
                        res=res,
                        wait=(m5.t[j] + 300 - (tb + 3600)) / 60, swing_age=(j - p) * 5, spread_r=spread / R)
    return dict(skip="待ちすぎ")


def run(sym, ks=(1, 2, 3, 5, 8, 12), rr=1.5):
    m5 = M5(sym)
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    E = pd.read_csv(ROOT / "work/aoi_v8" / DIAG[sym])
    rows = []
    for k in ks:
        piv = {1: swing_highs(m5.h, k), -1: swing_highs(-m5.l, k)}
        for e in E.itertuples():
            d = 1 if e.dir == "long" else -1
            x = bars[e.b]
            Lb = x["l"] if d == 1 else -x["h"]
            for sp in (0.0, SPREADS[sym]):
                r = trade(m5, piv[d], x["t"], d, Lb, e.atr, sp, k, rr=rr)
                if r is None:
                    continue
                rows.append(dict(sym=sym, b=e.b, d=d, date=e.date, year=e.year, k=k, spread=sp, **r))
    return pd.DataFrame(rows)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(LT.SEED)
    T = pd.concat([run(s) for s in SPREADS], ignore_index=True)
    T.to_csv(OUT / "trades.csv.gz", index=False, float_format="%.6g")
    lines = ["# 5分足のスイングハイを終値で抜けて入る形（主の形、RR 1:1.5、探索期間）",
             "前回の記録（k=3：1,758取引・Net R コストなし −0.040・コスト込み −0.140、R÷ATR 0.94）との照合用。"]
    for k, g in T.groupby("k"):
        z, c = g[(g.spread == 0) & (g.skip == "")], g[(g.spread > 0) & (g.skip == "")]
        n_ev = g[g.spread == 0].b.count()
        lo, hi = LT.boot_ci(c.net.to_numpy(), c.date.to_numpy(), rng)
        lines.append(f"- k={k}: 取引 {len(c):,}（{len(c) / n_ev:.0%}）  勝率 {(c.res == 'TP').mean():.1%}  コストなし {z.net.mean():+.3f}  "
                     f"コスト込み {c.net.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  R÷ATR 中央値 {c.r_atr.median():.2f}  スプレッド÷R 中央値 {c.spread_r.median():.1%}  "
                     f"待ち 中央値 {c.wait.median():.0f}分  見送り：" + "・".join(f"{s} {n}" for s, n in g[g.spread > 0].skip.value_counts().items() if s))
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
