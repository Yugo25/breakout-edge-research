"""第8.6版の候補の検証（探索期間のみ）：1h の確定ブレイク → 5分足で 1h ブレイク足の高値（安値）の実体抜けを待つ執行。

1. 第8.4版の候補の確定ブレイク（XAUUSD・EURUSD、Dukascopy）に、第8.6版の属性（v86.annotate）を付ける
2. 本人の執行モデル（v86.exec_trade）をシミュレーションし、属性ごと・執行の形ごとに成績を比べる
3. 比較の相手：ただの高値のブレイク（直近12本の実体の高値を 0.32×ATR 超えて終値で抜けた足で、事象でないもの）に同じ執行

使い方: python3 studies/06-aoi-v8-detection/pipeline/v86_test.py
出力:   studies/06-aoi-v8-detection/results/v86_test/summary.out、trades.csv.gz、variants.csv
"""
import gzip
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
import tip_aoi as T  # noqa: E402
import v84  # noqa: E402
import v86  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

OUT = ROOT / "studies/06-aoi-v8-detection/results/v86_test"
SPREADS = {"XAUUSD": 0.35, "EURUSD": 0.00008}
SEED = 20261111
B = 2000
P84 = v84.PARAMS_V84
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def boot_ci(x, groups, rng, b=B):
    x = np.asarray(x, float)
    codes = pd.factorize(np.asarray(groups))[0]
    sums = np.bincount(codes, weights=x)
    cnts = np.bincount(codes)
    pick = rng.integers(0, len(sums), (b, len(sums)))
    return np.percentile(sums[pick].sum(1) / np.maximum(1, cnts[pick].sum(1)), [2.5, 97.5])


class M5:
    def __init__(self, sym):
        b = json.loads(gzip.open(ROOT / f"data/ohlcv-5m-dukascopy/{sym}.json.gz").read())["bars"]
        self.t = np.array(b["t"])
        self.o, self.h, self.l, self.c = (np.array(b[k], float) for k in "ohlc")

    def al(self, d):
        if d == 1:
            return self.h, self.l, self.o, self.c
        return -self.l, -self.h, -self.o, -self.c


def build(sym):
    """探索期間の事象（第8.4版 + 第8.6版の属性）と、比較の相手（ただの高値）。"""
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    ev, atr = v84.detect(bars, P84)
    mir = T.mirror(bars)
    lg = {1: v84.Long84(bars, atr, P84), -1: v84.Long84(mir, atr, P84)}
    rows = []
    evset = set()
    for e in ev:
        evset.add(e["b"])
        if split_of(bars, e["b"], 27) != "explore":
            continue
        d = 1 if e["dir"] == "long" else -1
        bs = bars if d == 1 else mir
        a = v86.annotate(lg[d], bs, e["b"], d * e["L"], e["atr"], P84)
        x = bars[e["b"]]
        rows.append(dict(grp="AOI", sym=sym, b=e["b"], d=d, t=x["t"], atr=e["atr"], L=e["L"], points=e["points"],
                         rebounds=len(e["tips"]), formation=e["formation"], **a))
    for b in range(200, len(bars) - 30):
        A = atr[b - 1]
        if b in evset or not A or split_of(bars, b, 27) != "explore":
            continue
        for d, bs in ((1, bars), (-1, mir)):
            M = max(T.body_hi(bs[q]) for q in range(b - 12, b))
            if bs[b]["c"] > M + P84["brk"] * A:
                rows.append(dict(grp="ただの高値", sym=sym, b=b, d=d, t=bars[b]["t"], atr=A))
    return bars, pd.DataFrame(rows)


def run(sym, bars, E, m5, pivs, p, spread):
    pivo = {1: v86.swing_highs(-m5.l, p["sl_piv"]), -1: v86.swing_highs(m5.h, p["sl_piv"])}
    out = []
    for e in E.itertuples():
        x = bars[e.b]
        Hb, Lb = (x["h"], x["l"]) if e.d == 1 else (-x["l"], -x["h"])
        r = v86.exec_trade(m5.t, m5.al(e.d), pivs[e.d], pivo[e.d], e.d, x["t"], Hb, Lb, e.atr, spread, p)
        if r is not None:
            out.append(dict(i=e.Index, **r))
    return pd.DataFrame(out).set_index("i")


BOOLS = ["tip_brk", "sweep", "blank_mid", "away"]


def aoi(X):
    Z = X[X.grp == "AOI"].copy()
    Z[BOOLS] = Z[BOOLS].astype(bool)
    return Z


def stat(name, X, rng, col="net"):
    tr = X[X.skip == ""]
    if len(tr) < 20:
        return f"- {name}: 事象 {len(X):,}・取引 {len(tr):,}（少なすぎる）"
    lo, hi = boot_ci(tr[col].to_numpy(), tr.date.to_numpy(), rng)
    return (f"- {name}: 事象 {len(X):,}・取引 {len(tr):,}（{len(tr) / len(X):.0%}）  勝率 {(tr.res == 'TP').mean():.1%}  "
            f"RR 中央値 {tr.rr.median():.2f}  コストなし {tr.net0.mean():+.3f}  コスト込み {tr[col].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    data = {}
    for sym in SPREADS:
        bars, E = build(sym)
        m5 = M5(sym)
        data[sym] = (bars, E, m5)
    variants = {
        "主の形（本人の執行）": {},
        "起点が近いとき 0.6ATR まで広げる（旧）": dict(floor="widen"),
        "起点が近いとき 0.25ATR まで広げる（第1案）": dict(floor="widen", min_r=0.25),
        "起点が近いとき 1.0ATR まで広げる": dict(floor="widen", min_r=1.0),
        "起点が 0.3ATR より近いとき 1h ブレイク足の端": dict(min_r=0.3),
        "起点が 1.0ATR より近いとき 1h ブレイク足の端": dict(min_r=1.0),
        "SL 5分足の谷（0.5ATR 以上離れたもの）": dict(sl_mode="pivot", min_r=0.5),
        "SL 1h ブレイク足の安値（上限）に固定": dict(min_r=99.0),
        "戻り待ち：きっかけのあと 1h ブレイク足の高値に指値（1時間）": dict(trigger="retest"),
        "TP 固定 1R": dict(tp_mode="1.0"),
        "TP 固定 1.5R": dict(tp_mode="1.5"),
        "TP 固定 2R": dict(tp_mode="2.0"),
        "TP 固定 3R": dict(tp_mode="3.0"),
        "+1R で建値に移す": dict(be=1.0),
        "待ち 1時間": dict(wait=12),
        "待ち 4時間": dict(wait=48),
        "TP の山 左右6本": dict(tp_piv=6),
        "TP の山 左右24本": dict(tp_piv=24),
        "比較：確定直後に成行・SL ブレイク足の安値・TP 同じ": dict(trigger="now"),
    }
    allv = {}
    for vname, over in variants.items():
        p = dict(v86.P86, **over)
        parts = []
        for sym, (bars, E0, m5) in data.items():
            E = E0 if not over else E0[E0.grp == "AOI"]
            pivs = {1: v86.swing_highs(m5.h, p["tp_piv"]), -1: v86.swing_highs(-m5.l, p["tp_piv"])}
            r1 = run(sym, bars, E, m5, pivs, p, SPREADS[sym])
            r0 = run(sym, bars, E, m5, pivs, p, 0.0)
            X = E.join(r1, how="inner")
            X["net0"] = r0.net.reindex(X.index)
            X["date"] = pd.to_datetime(X.t, unit="s", utc=True).dt.strftime("%Y-%m-%d")
            X["year"] = X.date.str[:4].astype(int)
            parts.append(X)
        allv[vname] = pd.concat(parts, ignore_index=True)
    M = allv["主の形（本人の執行）"]
    M.to_csv(OUT / "trades.csv.gz", index=False, float_format="%.6g")
    A = aoi(M)

    say("# 第8.6版の候補の検証（探索期間、XAUUSD・EURUSD、Dukascopy。コスト：XAUUSD 0.35ドル・EURUSD 0.8pips）")
    say("Net R：1R＝入値から SL まで。区間は日単位のブートストラップ 95%。")
    say("\n## 1. 本人の執行モデル（主の形）")
    say(stat("AOI の確定ブレイク（第8.4版の事象すべて）", A, rng))
    say(stat("比較：ただの高値のブレイク（同じ執行）", M[M.grp == "ただの高値"], rng))
    for sym in SPREADS:
        say(stat(f"AOI・{sym}", A[A.sym == sym], rng))
    say("- 見送りの内訳（AOI）：" + "・".join(f"{k} {n}" for k, n in A.skip.value_counts().items() if k)
        + f"  ／ 取引の結果：" + "・".join(f"{k} {n}" for k, n in A[A.skip == ''].res.value_counts().items()))
    tr = A[A.skip == ""]
    say(f"- 取引の中身：リスク÷ATR 中央値 {tr.r_atr.median():.2f}、スプレッド÷R 中央値 {tr.spread_r.median():.1%}、待ち 中央値 {tr.wait.median():.0f}分、"
        f"TP が山 {((tr.rr - 2.0).abs() > 1e-9).mean():.0%}・既定の2R {((tr.rr - 2.0).abs() <= 1e-9).mean():.0%}")

    say("\n## 2. フィードバックから作った属性ごと（主の形、AOI）")
    cuts = [("ヒゲ先の線も終値で越えた（tip_brk）", A.tip_brk), ("ヒゲ先の線は越えていない", ~A.tip_brk),
            ("刈り取りなし", ~A.sweep), ("刈り取りあり（直前6本にヒゲが線を1ATR以上越えた）", A.sweep),
            ("中抜けでない", ~A.blank_mid), ("中抜け（離れて戻って6本未満でブレイク）", A.blank_mid),
            ("箱の型", ~A.away), ("離れて戻った型", A.away),
            ("離れて戻った型・戻ってから12本以上", A.away & (A.late_span >= 12)),
            ("第8.6版の候補：刈り取りなし・中抜けでない", ~A.sweep & ~A.blank_mid),
            ("第8.6版の候補から外れた事象", A.sweep | A.blank_mid),
            ("参考（削除した見送り）：刈り取りなし・中抜けでない・ヒゲ先の線も越えた", A.tip_brk & ~A.sweep & ~A.blank_mid)]
    for name, m in cuts:
        say(stat(name, A[m], rng))
    say(f"- ヒゲ先の線：検出の線からの差の中央値 {A.tip_shift.abs().median():.2f}ATR、0.1ATR 以上動いた事象 {(A.tip_shift.abs() >= 0.1).mean():.0%}、"
        f"ヒゲ先が2本以上そろった事象 {(A.tip_n >= 2).mean():.0%}")
    K = A[~A.sweep & ~A.blank_mid]
    for sym in SPREADS:
        say(stat(f"第8.6版の候補・{sym}", K[K.sym == sym], rng))
    yy = K[K.skip == ""].groupby(["sym", "year"]).net.agg(["size", "mean"])
    say("- 第8.6版の候補・年ごと（コスト込み、取引数）：" + "  ".join(f"{s[:3]}{y} {r['mean']:+.2f}({int(r['size'])})" for (s, y), r in yy.iterrows()))

    say("\n## 3. 執行の形を変えた場合（AOI の事象すべて／第8.6版の候補）")
    vrow = []
    for vname, X in allv.items():
        Xa = aoi(X)
        Xk = Xa[~Xa.sweep & ~Xa.blank_mid]
        say(stat(vname + "｜すべて", Xa, rng))
        say(stat(vname + "｜候補", Xk, rng))
        for nm, Z in (("all", Xa), ("v86", Xk), ("plain", X[X.grp == "ただの高値"])):
            t_ = Z[Z.skip == ""]
            if not len(Z):
                continue
            lo, hi = boot_ci(t_.net.to_numpy(), t_.date.to_numpy(), rng) if len(t_) > 20 else (np.nan, np.nan)
            vrow.append(dict(variant=vname, set=nm, events=len(Z), trades=len(t_), win=(t_.res == "TP").mean(),
                             gross=t_.net0.mean(), net=t_.net.mean(), lo=lo, hi=hi))
    pd.DataFrame(vrow).to_csv(OUT / "variants.csv", index=False, float_format="%.4g")

    say("\n## 4. 取引になった事象・ならなかった事象を、1h の終値で入った場合の成績で比べる（選ばれ方）")
    N = allv["比較：確定直後に成行・SL ブレイク足の安値・TP 同じ"]
    N = aoi(N).set_index(["sym", "b"])
    Mi = A.set_index(["sym", "b"])
    both = N.join(Mi[["skip"]].rename(columns={"skip": "skip_main"}), how="inner")
    for k, g in both.groupby("skip_main"):
        say(f"- 主の形で「{k or '取引'}」だった事象 {len(g):,}件：確定直後に入った場合 コストなし {g.net0.mean():+.3f}")
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
