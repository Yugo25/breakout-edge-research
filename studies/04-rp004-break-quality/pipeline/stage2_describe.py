"""RP-004 段階2：探索期間での記述（計画 §5 で事前に決めた内容だけ）。

使い方: python3 studies/04-rp004-break-quality/pipeline/stage2_describe.py   （先に build_table.py）
出力:   studies/04-rp004-break-quality/results/stage2_describe.out、stage2_describe.json、stage2_quintiles.csv
"""
import json
import math

import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import RESULTS, SEED, WORK

B = 2000
rng = np.random.default_rng(SEED)
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def slope(d, cols):
    X = sm.add_constant(d[cols], has_constant="add")
    return sm.Logit(d["fx_win"], X).fit(disp=0).params[cols].to_numpy()


def boot_slope(d, cols):
    groups = [g.index.to_numpy() for _, g in d.groupby("date")]
    out = []
    for _ in range(B):
        idx = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        try:
            out.append(slope(d.loc[idx], cols))
        except Exception:
            continue
    return np.percentile(np.array(out), [2.5, 97.5], axis=0)


def main():
    t = pd.read_csv(WORK / "table.csv")
    t["lscore"] = logit(t["score"])
    t["lratio"] = np.log(t["ratio"].clip(0.02))
    t["lbody"] = np.log(t["body_atr"].clip(0.02))
    res = {}
    say(f"RP-004 段階2：探索期間の第7版の事象 {len(t)}件（{t['year'].min()}〜{t['year'].max()}年）")
    say(f"全体の fx_win {t['fx_win'].mean():.1%}、ランダムな目安 {t['rw'].mean():.1%}、超過 {t['fx_win'].mean() - t['rw'].mean():+.1%}")
    say()

    say("1. 点数の5分位ごと（1 = 点数が低い = 続伸する形に近い）")
    t["q"] = pd.qcut(t["score"], 5, labels=[1, 2, 3, 4, 5])
    rows = []
    for q, g in t.groupby("q", observed=True):
        lo, hi = wilson(int(g["fx_win"].sum()), len(g))
        rows.append(dict(q=int(q), n=len(g), score_lo=g["score"].min(), score_hi=g["score"].max(), fx_win=g["fx_win"].mean(),
                         ci_lo=lo, ci_hi=hi, rw=g["rw"].mean(), excess=g["fx_win"].mean() - g["rw"].mean()))
        say(f"  {int(q)}: 点数 {g['score'].min():.2f}〜{g['score'].max():.2f}  {len(g)}件  fx_win {g['fx_win'].mean():.1%}"
            f"（{lo:.1%}〜{hi:.1%}）  目安 {g['rw'].mean():.1%}  超過 {g['fx_win'].mean() - g['rw'].mean():+.1%}")
    top = t[t["score"] >= t["score"].quantile(0.9)]
    lo, hi = wilson(int(top["fx_win"].sum()), len(top))
    say(f"  上位10%（点数 ≥ {t['score'].quantile(0.9):.2f}）: {len(top)}件  fx_win {top['fx_win'].mean():.1%}（{lo:.1%}〜{hi:.1%}）"
        f"  超過 {top['fx_win'].mean() - top['rw'].mean():+.1%}")
    pd.DataFrame(rows).to_csv(RESULTS / "stage2_quintiles.csv", index=False, float_format="%.6g")
    say()

    say("2. fx_win を logit(点数) で説明するロジスティック回帰（傾きが負なら、点数が高いほど届きにくい）")
    b = slope(t, ["lscore"])[0]
    ci = boot_slope(t, ["lscore"])[:, 0]
    res["slope_lscore"] = dict(est=float(b), ci=[float(ci[0]), float(ci[1])])
    say(f"  傾き {b:+.3f}（日付のまとまりの復元抽出 95%区間 {ci[0]:+.3f}〜{ci[1]:+.3f}）")
    say()

    say("3. 成分を別々に（log 比、log 実体）")
    bb = slope(t, ["lratio", "lbody"])
    cc = boot_slope(t, ["lratio", "lbody"])
    res["components"] = dict(lratio=dict(est=float(bb[0]), ci=cc[:, 0].tolist()), lbody=dict(est=float(bb[1]), ci=cc[:, 1].tolist()))
    say(f"  log 比   {bb[0]:+.3f}（{cc[0, 0]:+.3f}〜{cc[1, 0]:+.3f}）  ← 仮説の向きは負")
    say(f"  log 実体 {bb[1]:+.3f}（{cc[0, 1]:+.3f}〜{cc[1, 1]:+.3f}）  ← 仮説の向きは正（実体が大きいほど届きやすい）")
    say()

    say("4. 感度分析（logit(点数) の傾き）")
    for name, d in [("層Nを除く", t[t["layer_n"] == 0]), ("買い", t[t["dir"] == "long"]), ("売り", t[t["dir"] == "short"])]:
        d = d.reset_index(drop=True)
        b = slope(d, ["lscore"])[0]
        ci = boot_slope(d, ["lscore"])[:, 0]
        res[f"sens_{name}"] = dict(n=len(d), est=float(b), ci=ci.tolist())
        say(f"  {name}（{len(d)}件）: {b:+.3f}（{ci[0]:+.3f}〜{ci[1]:+.3f}）")
    yr = []
    for y, g in t.groupby("year"):
        try:
            yr.append((y, len(g), slope(g, ["lscore"])[0]))
        except Exception:
            pass
    say("  年ごと: " + "、".join(f"{y} {s:+.2f}（{n}件）" for y, n, s in yr))
    say(f"  傾きが負の年 {sum(s < 0 for _, _, s in yr)}/{len(yr)}")
    say()

    say("5. 確認期間（327件）での検出力（片側5%、点数の分布は探索期間と同じと仮定、各1,000回のシミュレーション）")
    base = t["fx_win"].mean()
    ls = t["lscore"].to_numpy()
    pw = {}
    for beta in [-0.05, -0.10, -0.15, -0.20, -0.30]:
        hit = 0
        a0 = logit(np.array([base]))[0] - beta * ls.mean()
        for _ in range(1000):
            x = rng.choice(ls, 327)
            y = rng.random(327) < 1 / (1 + np.exp(-(a0 + beta * x)))
            m = sm.Logit(y.astype(int), sm.add_constant(x)).fit(disp=0)
            hit += (m.params[1] / m.bse[1]) < -1.645
        pw[beta] = hit / 1000
        say(f"  傾き {beta:+.2f}: 検出力 {hit / 1000:.0%}")
    res["power"] = pw
    (RESULTS / "stage2_describe.out").write_text("\n".join(lines) + "\n")
    (RESULTS / "stage2_describe.json").write_text(json.dumps(res, ensure_ascii=False, indent=1, default=float))


if __name__ == "__main__":
    main()
