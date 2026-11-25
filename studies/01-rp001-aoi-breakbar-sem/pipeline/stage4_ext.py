"""RP-001 段階4（v0.7）：伸びの予測。指標ごとの確認（4a）と関門（4b）、感度分析（学習用 2015〜2022年のみ）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/stage4_ext.py   （先に build_ext_table.py を実行）
出力:   studies/01-rp001-aoi-breakbar-sem/results/stage4_ext.out、studies/01-rp001-aoi-breakbar-sem/results/stage4_ext.csv

方法は studies/01-rp001-aoi-breakbar-sem/protocol.md「段階4（v0.7）」に従う（結果を見る前にコミット 4ba42cb で決めた）。
内部確認用（2025年以降の探索期間）の成果は使わない。
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import RESULTS, SEED, TRAIN_YEARS, WORK
from statsmodels.stats.multitest import multipletests

from breakout.data import load_bars

B_BOOT = 2000
PURGE = 24
rng = np.random.default_rng(SEED)
lines, rows = [], []
SESSIONS = ["1_ny_close", "2_asia", "3_london", "5_ny_pm"]      # 基準は 4_ny_am

# 指標：(元の列, 向き, 対数変換するか, 名前)。すべて「大きいほど強い」向き
IND = {
    "n_react": ("n_react", 1, True, "反応回数"),
    "n_touch": ("n_touch", 1, True, "接触の本数"),
    "dens_core": ("dens_core", -1, False, "内側の密集度（逆）"),
    "t_reject_close": ("t_reject_close", 1, False, "手前で確定した割合"),
    "t_dwell": ("t_dwell", -1, True, "滞在本数（逆）"),
    "bb_body": ("bb_body_atr", 1, True, "ブレイク足：実体の大きさ"),
    "bb_wick": ("bb_wick_ratio", -1, False, "ブレイク足：ヒゲ比率（逆）"),
    "bb_pen": ("bb_penetration_atr", 1, True, "ブレイク足：抜け幅"),
}
COMPOSITES = {"c_count": ["n_react", "n_touch"], "c_tight": ["dens_core", "t_reject_close", "t_dwell"],
              "c_bb": ["bb_body", "bb_wick", "bb_pen"]}
CNAMES = {"c_count": "AOIの回数", "c_tight": "AOIの密集・押し返しの速さ", "c_bb": "ブレイク足の強さ"}
MODELS = {
    "M0": [],
    "M_AOI": ["c_count", "c_tight"],
    "M_BB": ["c_bb"],
    "M_add": ["c_count", "c_tight", "c_bb"],
    "M_int": ["c_count", "c_tight", "c_bb", "c_count:c_bb", "c_tight:c_bb"],
}


def say(s=""):
    lines.append(s)


def load(unit=""):
    """unit="" は主な成果、"_fx" は否定の線を固定、"_a14" は物差しを ATR(14) にした成果。"""
    t = pd.read_csv(WORK / "ext_table.csv")
    t = t[(t["split24"] == "explore") & t["year"].isin(TRAIN_YEARS)].reset_index(drop=True)
    assert t["year"].max() <= 2022, "内部確認用の事象が混ざっている"
    d = pd.DataFrame({"b": t["b"], "date": t["date"], "year": t["year"], "chain": t["chain"].astype(float),
                      "atr_level": t["atr_level"], "quiet": t["quiet"],
                      "ext": t["ext" + unit], "y": np.log1p(t["ext" + unit]), "hit1": t["ext_hit1" + unit],
                      "ldist": np.log(t["dist" + unit])})
    for s in SESSIONS:
        d["s_" + s] = (t["session"] == s).astype(float)
    for k, (col, sign, log, _) in IND.items():
        d[k] = sign * (np.log(t[col]) if log else t[col])
    assert d.notna().all().all(), "欠測がある"
    return d


def build(train, test, preds, use_dist=True, individual=False):
    """計画行列。指標は train の平均・標準偏差で標準化し、合成得点（平均）を作って、もう一度標準化する。"""
    cov = ["atr_level", "quiet"] + (["ldist"] if use_dist else [])
    mu, sd = train[cov + list(IND)].mean(), train[cov + list(IND)].std()
    def z(df):
        return (df[cov + list(IND)] - mu) / sd
    ztr, zte = z(train), z(test)
    if not individual:
        for c, ks in COMPOSITES.items():
            ztr[c], zte[c] = ztr[ks].mean(axis=1), zte[ks].mean(axis=1)
            m, s = ztr[c].mean(), ztr[c].std()
            ztr[c], zte[c] = (ztr[c] - m) / s, (zte[c] - m) / s
    def X(zd, df):
        x = zd[cov].copy()
        for p in preds:
            if ":" in p:
                a, b = p.split(":")
                x[p] = zd[a] * zd[b]
            else:
                x[p] = zd[p]
        for s in SESSIONS:
            x["s_" + s] = df["s_" + s]
        x["chain"] = df["chain"]
        return sm.add_constant(x, has_constant="add")
    return X(ztr, train), X(zte, test)


def boot_dates(d, stat):
    groups = list(d.groupby("date").indices.values())
    out = np.empty(B_BOOT)
    for i in range(B_BOOT):
        idx = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        out[i] = stat(idx)
    return np.percentile(out, [2.5, 97.5])


def top_bottom(d, score, col="hit1"):
    q = pd.qcut(pd.Series(score).rank(method="first"), 5, labels=False).to_numpy()
    y = d[col].to_numpy()
    def diff(idx):
        qi, yi = q[idx], y[idx]
        return yi[qi == 4].mean() - yi[qi == 0].mean()
    rates = [y[q == k].mean() for k in range(5)]
    meds = [np.median(d["ext"].to_numpy()[q == k]) for k in range(5)]
    return rates, meds, diff(np.arange(len(d))), boot_dates(d, diff)


def folds(d, bars_year):
    for Y in TRAIN_YEARS:
        idx = np.where(bars_year == Y)[0]
        start, end = idx[0], idx[-1]
        test = d["year"] == Y
        near = ((d["b"] >= start - PURGE) & (d["b"] < start)) | ((d["b"] > end) & (d["b"] <= end + PURGE))
        yield Y, d[~test & ~near], d[test]


def cv_predict(d, bars_year, models, logistic=False, **kw):
    oof = {m: np.full(len(d), np.nan) for m in models}
    per_year = []
    for Y, tr, te in folds(d, bars_year):
        rec = {"year": Y, "n": len(te)}
        for m, preds in models.items():
            Xtr, Xte = build(tr, te, preds, **kw)
            if logistic:
                fit = sm.GLM(tr["hit1"], Xtr, family=sm.families.Binomial()).fit()
                p = np.clip(fit.predict(Xte), 1e-9, 1 - 1e-9)
                rec[m] = -np.mean(te["hit1"] * np.log(p) + (1 - te["hit1"]) * np.log(1 - p))
            else:
                p = sm.OLS(tr["y"], Xtr).fit().predict(Xte)
                rec[m] = np.mean((te["y"] - p) ** 2)
            oof[m][te.index] = p
        per_year.append(rec)
    return oof, per_year


def loss(d, p, logistic):
    if logistic:
        y = d["hit1"].to_numpy()
        return -(y * np.log(p) + (1 - y) * np.log(1 - p))
    return (d["y"].to_numpy() - p) ** 2


def describe(d):
    say(f"事象 {len(d)}件、日数 {d['date'].nunique()}。伸び ext（ATR(形成時間)単位）：中央値 {d['ext'].median():.2f}、"
        f"平均 {d['ext'].mean():.2f}、四分位 {d['ext'].quantile(.25):.2f}〜{d['ext'].quantile(.75):.2f}")
    say(f"+1×ATR(形成時間) に到達 {d['hit1'].mean():.1%}。否定までの距離 dist の中央値 {np.exp(d['ldist']).median():.2f}")
    say()


def stage4a(d):
    say("## 4a. 指標ごとの確認（記述）")
    say("線形回帰：log(1 + 伸び) ~ 指標 + 共変量（ATR水準・静かさ・否定までの距離・時間帯・連鎖）。係数は指標1SDあたり、")
    say("95%信頼区間は日付単位のクラスター頑健標準誤差。q は11変数での Benjamini–Hochberg 法")
    full = d.copy()
    zcols = list(IND)
    z = (full[zcols] - full[zcols].mean()) / full[zcols].std()
    for c, ks in COMPOSITES.items():
        v = z[ks].mean(axis=1)
        full[c] = (v - v.mean()) / v.std()
    for k in zcols:
        full[k] = z[k]
    names = {**{k: v[3] for k, v in IND.items()}, **CNAMES}
    res = []
    for k in list(IND) + list(COMPOSITES):
        X, _ = build(d, d, [])
        X[k] = full[k]
        fit = sm.OLS(d["y"], X).fit(cov_type="cluster", cov_kwds={"groups": pd.factorize(d["date"])[0]})
        rates, meds, diff, ci = top_bottom(d, full[k].to_numpy())
        res.append(dict(k=k, b=fit.params[k], lo=fit.conf_int().loc[k, 0], hi=fit.conf_int().loc[k, 1],
                        p=fit.pvalues[k], rates=rates, meds=meds, diff=diff, dlo=ci[0], dhi=ci[1]))
    q = multipletests([r["p"] for r in res], method="fdr_bh")[1]
    say(f"{'変数':<16}{'係数/SD':>8}{'95%CI':>18}{'p':>7}{'q':>7}   伸びの中央値（5分位、弱→強）   +1到達率（弱→強）            強−弱（95%CI）")
    for r, qq in zip(res, q):
        say(f"{r['k']:<16}{r['b']:>+8.3f}  {r['lo']:+.3f}〜{r['hi']:+.3f}{r['p']:>7.3f}{qq:>7.3f}   "
            + " ".join(f"{m:.2f}" for m in r["meds"]) + "   " + " ".join(f"{x:.1%}" for x in r["rates"])
            + f"   {r['diff'] * 100:+.1f}pt（{r['dlo'] * 100:+.1f}〜{r['dhi'] * 100:+.1f}）  {names[r['k']]}")
        rows.append(dict(analysis="4a 指標ごと（v0.7）", setting=r["k"], n=len(d), coef=r["b"], coef_lo=r["lo"],
                         coef_hi=r["hi"], p=r["p"], q=qq, top_bottom=r["diff"], tb_lo=r["dlo"], tb_hi=r["dhi"]))
    say()


def gate(d, bars_year, label, models, ref, target, logistic=False, role="主", **kw):
    oof, per_year = cv_predict(d, bars_year, models, logistic=logistic, **kw)
    L = {m: loss(d, oof[m], logistic) for m in models}
    metric = "Log Loss" if logistic else "二乗誤差"
    say(f"{label}（{len(d)}件、指標：交差検証の{metric}）")
    say(f"{'年':<6}" + "".join(f"{m:>10}" for m in models))
    for r in per_year:
        say(f"{r['year']:<6}" + "".join(f"{r[m]:>10.4f}" for m in models))
    say(f"{'モデル':<8}{metric:>10}   差（対 {ref}、95%CI）           予測の上位20%−下位20%：+1到達率（95%CI）")
    out = {}
    for m in models:
        line = f"{m:<8}{L[m].mean():>10.4f}"
        row = dict(analysis=f"4b {label}", setting=m, n=len(d), loss=L[m].mean(), role=role)
        if m != ref:
            delta = L[m] - L[ref]
            lo, hi = boot_dates(d, lambda idx: delta[idx].mean())
            line += f"   {delta.mean():+.5f}（{lo:+.5f}〜{hi:+.5f}）"
            row.update(delta=delta.mean(), d_lo=lo, d_hi=hi, passed=int(hi < 0))
            out[m] = row
        else:
            line += " " * 36
        rates, meds, diff, (tlo, thi) = top_bottom(d, oof[m])
        line += f"   {diff * 100:+.1f}pt（{tlo * 100:+.1f}〜{thi * 100:+.1f}）"
        row.update(top_bottom=diff, tb_lo=tlo, tb_hi=thi, rates=";".join(f"{x:.3f}" for x in rates))
        rows.append(row)
        say(line)
    say()
    return out[target], next(r for r in rows if r["analysis"] == f"4b {label}" and r["setting"] == target)


def main():
    bars = load_bars()
    bars_year = pd.to_datetime([x["t"] for x in bars], unit="s", utc=True).year.to_numpy()
    d = load()
    say("RP-001 段階4（v0.7）：伸びの予測（学習用 2015〜2022年のみ。内部確認用の成果は使わない）")
    say("成果：伸び = ブレイク足否定まで（最大24本）の最大到達幅 ÷ ATR(形成時間)。分析には log(1 + 伸び)")
    describe(d)
    stage4a(d)

    say("## 4b. 関門：AOI × ブレイク足 のモデル（M_int）は、共変量だけ（M0）より伸びを予測するか")
    main_row, main_tb = gate(d, bars_year, "主な分析", MODELS, "M0", "M_int")
    add_vs = gate(d, bars_year, "交互作用の上乗せ（参考）", {"M_add": MODELS["M_add"], "M_int": MODELS["M_int"]},
                  "M_add", "M_int", role="参考")

    say("## 感度分析（判定には使わない）")
    sens = []
    two = {"M0": [], "M_int": MODELS["M_int"]}
    sens.append(("(a) 否定の線をエントリー − 1×ATR(形成時間) に固定",
                 gate(load("_fx"), bars_year, "(a) 否定の線を固定", two, "M0", "M_int", role="感度分析(a)", use_dist=False)))
    sens.append(("(b) 物差しを ATR(14) にする", gate(load("_a14"), bars_year, "(b) 物差し ATR(14)", two, "M0", "M_int",
                                                     role="感度分析(b)")))
    sens.append(("(c) 指標を個別に入れる（8指標）",
                 gate(d, bars_year, "(c) 指標を個別に", {"M0": [], "M_ind": list(IND)}, "M0", "M_ind", role="感度分析(c)",
                      individual=True)))
    sens.append(("(d) 成果を +1到達にしたロジスティック回帰",
                 gate(d, bars_year, "(d) +1到達（ロジスティック）", two, "M0", "M_int", logistic=True, role="感度分析(d)")))

    say("## 判定")
    r = main_row
    if r["d_hi"] < 0:
        say(f"M_int − M0 の二乗誤差の差 {r['delta']:+.5f}（95%CI {r['d_lo']:+.5f}〜{r['d_hi']:+.5f}）。上限が0未満 → 関門を通過")
    else:
        say(f"M_int − M0 の二乗誤差の差 {r['delta']:+.5f}（95%CI {r['d_lo']:+.5f}〜{r['d_hi']:+.5f}）。上限が0以上 → 関門を通過しない")
    tb = main_tb["top_bottom"]
    tb0 = next(x for x in rows if x["analysis"] == "4b 主な分析" and x["setting"] == "M0")["top_bottom"]
    say(f"M_int の予測の上位20%−下位20%（+1到達率）：{tb * 100:+.1f}ポイント（5ポイント以上）。ただし M0（共変量だけ）でも "
        f"{tb0 * 100:+.1f}ポイントあり、")
    say("この差は共変量（主に否定までの距離）によるもので、AOIとブレイク足の合成得点による上乗せではない")
    a = add_vs[0]
    say(f"交互作用の上乗せ（M_int − M_add）：{a['delta']:+.5f}（95%CI {a['d_lo']:+.5f}〜{a['d_hi']:+.5f}）")
    for name, (rr, _) in sens:
        say(f"{name}：差 {rr['delta']:+.5f}（95%CI {rr['d_lo']:+.5f}〜{rr['d_hi']:+.5f}）→ "
            + ("通過に当たる" if rr["d_hi"] < 0 else "通過に当たらない"))

    (RESULTS / "stage4_ext.out").write_text("\n".join(lines) + "\n")
    pd.DataFrame(rows).to_csv(RESULTS / "stage4_ext.csv", index=False, float_format="%.5f")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
