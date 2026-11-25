"""RP-005 §3・§4：事象・比較の相手の表を作る（探索期間のみ）。

事象：AOI検出 第8.4版の候補の確定ブレイク（XAUUSD・EURUSD、Dukascopy 1h）。
比較の相手：ランダム（同じ銘柄・年・UTC の時・向き）と、ただの高値（直近12本の実体の高値を終値で更新した足）。
予測の側の指標は diagnose_v84.py の定義をそのまま使う。成果の側は計画 §4.1 の y_k・z_k。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/build_table.py
出力:   work/rp005/table.csv、studies/07-rp005-post-break-trajectory/results/build_table.out
"""
import json
import math
import random
import sys
from collections import defaultdict

import numpy as np
import pandas as pd

from common import CUTS, HORIZON, K_BASE, ROOT, RESULTS, SEED, SYMBOLS, TABLE, V86_TRADES, WORK

sys.argv = sys.argv[:1]                      # diagnose_v84 は読み込み時に引数で銘柄を決めるので、空にしておく
import diagnose_v84 as D  # noqa: E402
import v84  # noqa: E402
from breakout.data import load_bars  # noqa: E402

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def trajectory(m, b, d, A):
    """計画 §4.1：区切りごとの1時間あたりの方向つきの値動き y と、時間をそろえた値幅の対数 z。"""
    H, L_, C, _ = m.al(d)
    out = {}
    for k in range(1, len(CUTS)):
        a, e = b + CUTS[k - 1], b + CUTS[k]
        ell = CUTS[k] - CUTS[k - 1]
        out[f"y{k}"] = (C[e] - C[a]) / A / ell
        rng = H[a + 1:e + 1].max() - L_[a + 1:e + 1].min()
        out[f"z{k}"] = math.log(max(rng, 1e-3 * A) / A / math.sqrt(ell))
    out["ret24"] = (C[b + HORIZON] - C[b]) / A
    out["logrange24"] = math.log(max(H[b + 1:b + HORIZON + 1].max() - L_[b + 1:b + HORIZON + 1].min(), 1e-3 * A) / A)
    out["ret8"] = (C[b + 8] - C[b]) / A
    return out


def base_row(m, b, d, A, sym, grp):
    r = dict(sym=sym, grp=grp, b=int(b), d=int(d), t=int(m.t[b]), date=m.date[b], year=int(m.year[b]),
             hour=int(m.hour[b]), atr=A)
    r.update(D.ctx_features(m, b, d, A))
    r.update(trajectory(m, b, d, A))
    return r


def build(sym, rnd):
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    m = D.Market(bars)
    cache = WORK / f"v84_events_{sym.lower()}.json"
    if cache.exists():
        ev = json.loads(cache.read_text())
    else:
        ev, _ = v84.detect(bars, v84.PARAMS_V84)
        cache.write_text(json.dumps(ev))
    ex = [e for e in ev if m.split[e["b"]] == "explore" and e["b"] + HORIZON < m.n]
    rows = []
    for e in ex:
        d = 1 if e["dir"] == "long" else -1
        b, A = e["b"], e["atr"]
        r = base_row(m, b, d, A, sym, "AOI")
        r.update(D.aoi_features(m, e, d, A))
        rows.append(r)
    ev_bd = {(e["b"], 1 if e["dir"] == "long" else -1) for e in ev}

    pool_rand, pool_mom = defaultdict(list), defaultdict(list)
    for d in (1, -1):
        _, _, C, O = m.al(d)
        M = pd.Series(np.maximum(C, O)).rolling(v84.PARAMS_V84["form_min"]).max().shift(1).to_numpy()
        for b in range(500, m.n - HORIZON - 1):
            if m.split[b] != "explore" or not m.atr[b - 1]:
                continue
            pool_rand[(m.year[b], m.hour[b], d)].append(b)
            if C[b] > M[b] and (b, d) not in ev_bd:
                pool_mom[(m.year[b], d)].append(b)
    for r in list(rows):
        b, d = r["b"], r["d"]
        for grp, pool in (("RND", pool_rand[(m.year[b], m.hour[b], d)]), ("MOM", pool_mom[(m.year[b], d)])):
            cand = [i for i in pool if i != b]
            for i in rnd.sample(cand, min(K_BASE, len(cand))):
                x = base_row(m, i, d, m.atr[i - 1], sym, grp)
                x["event_b"] = b
                rows.append(x)
    return pd.DataFrame(rows), len(ev), len(ex)


def main():
    rnd = random.Random(SEED)
    parts = []
    say("# RP-005 事象の表（探索期間のみ）")
    for sym in SYMBOLS:
        T, n_all, n_ex = build(sym, rnd)
        parts.append(T)
        say(f"{sym}: 第8.4版の事象 全期間 {n_all:,}件、探索期間 {n_ex:,}件。"
            + "、".join(f"{g} {int((T['grp'] == g).sum()):,}" for g in ("AOI", "RND", "MOM")))
    T = pd.concat(parts, ignore_index=True)
    # 計画 §4.2 の変換
    T["log_formation"] = np.log(T["formation"])
    T["log_gap_last"] = np.log1p(T["gap_last"])
    T["log_room_120"] = np.log1p(T["room_120"])
    # 第8.6版の刈り取りの深さ（v86_test の AOI 群から、銘柄・足・向きで結合）
    V = pd.read_csv(V86_TRADES, low_memory=False)
    V = V[V["grp"] == "AOI"][["sym", "b", "d", "sweep_x", "net", "net0", "skip"]].rename(
        columns={"net": "exec_net", "net0": "exec_net0", "skip": "exec_skip"})
    T = T.merge(V, on=["sym", "b", "d"], how="left")
    T.loc[T["grp"] != "AOI", ["sweep_x", "exec_net", "exec_net0", "exec_skip"]] = np.nan
    a = T[T["grp"] == "AOI"]
    say(f"第8.6版の執行の結果と結合できた事象: {a['sweep_x'].notna().sum():,} / {len(a):,}"
        f"（取引あり {a['exec_net'].notna().sum():,}）")
    T["train"] = T["year"].isin(list(range(2015, 2023)))
    for g in ("AOI", "RND", "MOM"):
        s = T[T["grp"] == g]
        say(f"{g}: 学習 {int(s['train'].sum()):,}・評価 {int((~s['train']).sum()):,}")
    T.to_csv(TABLE, index=False)
    (RESULTS / "build_table.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
