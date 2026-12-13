"""RP-001 段階4a・4b：指標ごとの確認と、「指標に予測の情報があるか」の関門（学習用 2015〜2022年のみ）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/stage4_gate.py
出力:   studies/01-rp001-aoi-breakbar-sem/results/stage4_gate.out  … 4a（指標ごとのオッズ比・5分位）と 4b（交差検証・関門の判定）
        studies/01-rp001-aoi-breakbar-sem/results/stage4_gate.csv  … 試行の記録に使う数値

方法は studies/01-rp001-aoi-breakbar-sem/protocol.md「段階4」に従う（結果を見る前にコミット 21d8d3e で決めた）。
statsmodels が必要（requirements.txt）。
内部確認用（2025年以降の探索期間）の成果は、ここでは使わない。
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import RESULTS, SEED, TABLE, TRAIN_YEARS
from statsmodels.stats.multitest import multipletests

from breakout.data import load_bars

B_BOOT = 2000
PURGE = 20                     # 評価する年の前後20本以内の事象は、学習側から除く
OUTCOME = "hit1R_035"
rng = np.random.default_rng(SEED)
lines, rows = [], []

# 指標：(元の列, 向き, 対数変換するか, 名前)。歪度の絶対値が1を超えた指標は対数変換（段階2の分布にもとづく）
INDICATORS = {
    "n_react": ("n_react", 1, True, "反応回数"),
    "dens_rev": ("density_atr", -1, False, "密集度（逆）"),
    "t_reject_close": ("t_reject_close", 1, False, "手前で確定した割合"),
    "t_dwell_rev": ("t_dwell", -1, True, "滞在本数（逆）"),
    "t_wick": ("t_wick", 1, False, "価格帯側のヒゲ比率"),
    "n_touch": ("n_touch", 1, True, "接触の本数"),
    "bb_body": ("bb_body_atr", 1, True, "ブレイク足：実体の大きさ"),
    "bb_wick_rev": ("bb_wick_ratio", -1, False, "ブレイク足：ヒゲ比率（逆）"),
    "bb_pen": ("bb_penetration_atr", 1, True, "ブレイク足：抜け幅"),
}
AOI = ["n_react", "dens_rev", "t_reject_close", "t_dwell_rev", "t_wick", "n_touch"]
BB = ["bb_body", "bb_wick_rev", "bb_pen"]
SESSIONS = ["1_ny_close", "2_asia", "3_london", "5_ny_pm"]      # 基準は 4_ny_am（件数が最も多い）
MODELS = {"M0": [], "M1": AOI + BB, "M_AOI": AOI, "M_BB": BB}


def say(s=""):
    lines.append(s)


def load():
    t = pd.read_csv(TABLE)
    t = t[(t["split"] == "explore") & t["year"].isin(TRAIN_YEARS)].copy()
    assert t["year"].max() <= 2022, "内部確認用の事象が混ざっている"
    d = pd.DataFrame({"b": t["b"], "date": t["date"], "year": t["year"], "y": t[OUTCOME].astype(int),
                      "atr_level": t["atr_level"], "chain": t["chain"], "session": t["session"]})
    for k, (col, sign, log, _) in INDICATORS.items():
        x = np.log(t[col]) if log else t[col]
        d[k] = sign * x
    for s in SESSIONS:
        d["s_" + s] = (d["session"] == s).astype(float)
    n0 = len(d)
    d = d.dropna().reset_index(drop=True)
    return d, n0 - len(d)


def design(train, test, preds):
    """共変量と指標の計画行列。連続量は train の平均・標準偏差で標準化する。"""
    cont = ["atr_level"] + preds
    mu, sd = train[cont].mean(), train[cont].std()
    def X(df):
        x = (df[cont] - mu) / sd
        for s in SESSIONS:
            x["s_" + s] = df["s_" + s]
        x["chain"] = df["chain"]
        return sm.add_constant(x, has_constant="add")
    return X(train), X(test)


def boot_dates(d, stat):
    """日付ブロック・ブートストラップ。stat(idx) は再抽出した行番号から統計量を返す。"""
    groups = list(d.groupby("date").indices.values())
    out = np.empty(B_BOOT)
    for i in range(B_BOOT):
        idx = np.concatenate([groups[j] for j in rng.integers(0, len(groups), len(groups))])
        out[i] = stat(idx)
    return np.percentile(out, [2.5, 97.5])


def auc(y, p):
    r = pd.Series(p).rank().to_numpy()
    n1 = y.sum()
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * (len(y) - n1))


def top_bottom(d, score):
    """score の上位20%と下位20%の到達率の差（同順位は行の順＝時刻順で分ける）と、その95%信頼区間。"""
    q = pd.qcut(pd.Series(score).rank(method="first"), 5, labels=False).to_numpy()
    y = d["y"].to_numpy()
    def diff(idx):
        qi, yi = q[idx], y[idx]
        return yi[qi == 4].mean() - yi[qi == 0].mean()
    rates = [y[q == k].mean() for k in range(5)]
    return rates, diff(np.arange(len(d))), boot_dates(d, diff)


def stage4a(d):
    say("## 4a. 指標ごとの確認（記述。ここの結果で指標を落とさない）")
    say("ロジスティック回帰：hit1R ~ 指標 + 共変量（ATR水準・時間帯・連鎖）。オッズ比は1SDあたり、")
    say("95%信頼区間は日付単位のクラスター頑健標準誤差。q は9指標での Benjamini–Hochberg 法")
    say()
    res = []
    for k in INDICATORS:
        Xtr, _ = design(d, d, [k])
        fit = sm.GLM(d["y"], Xtr, family=sm.families.Binomial()).fit(
            cov_type="cluster", cov_kwds={"groups": pd.factorize(d["date"])[0]})
        b, se = fit.params[k], fit.bse[k]
        rates, diff, ci = top_bottom(d, d[k].to_numpy())
        res.append(dict(k=k, OR=np.exp(b), lo=np.exp(b - 1.96 * se), hi=np.exp(b + 1.96 * se), p=fit.pvalues[k],
                        rates=rates, diff=diff, dlo=ci[0], dhi=ci[1]))
    q = multipletests([r["p"] for r in res], method="fdr_bh")[1]
    say(f"{'指標':<16}{'OR/SD':>7}{'95%CI':>16}{'p':>8}{'q':>7}   5分位の到達率（下位→上位）        上位−下位（95%CI）")
    for r, qq in zip(res, q):
        say(f"{r['k']:<16}{r['OR']:>7.3f}  {r['lo']:.3f}〜{r['hi']:.3f}{r['p']:>8.3f}{qq:>7.3f}   "
            + " ".join(f"{x:.1%}" for x in r["rates"])
            + f"   {r['diff'] * 100:+.1f}pt（{r['dlo'] * 100:+.1f}〜{r['dhi'] * 100:+.1f}）  {INDICATORS[r['k']][3]}")
        rows.append(dict(analysis="4a 指標ごと", setting=r["k"], n=len(d), OR=r["OR"], OR_lo=r["lo"], OR_hi=r["hi"],
                         p=r["p"], q=qq, top_bottom=r["diff"], tb_lo=r["dlo"], tb_hi=r["dhi"]))
    say()


def folds(d, bars_year):
    for Y in TRAIN_YEARS:
        idx = np.where(bars_year == Y)[0]
        start, end = idx[0], idx[-1]
        test = d["year"] == Y
        near = ((d["b"] >= start - PURGE) & (d["b"] < start)) | ((d["b"] > end) & (d["b"] <= end + PURGE))
        yield Y, d[~test & ~near], d[test], int(near.sum())


def stage4b(d):
    say("## 4b. 関門：指標に予測の情報があるか")
    say(f"交差検証：学習用の{len(TRAIN_YEARS)}年で1年ずつを評価用にする（評価する年の前後{PURGE}本以内の事象は学習側から除く）")
    bars = load_bars()
    bars_year = pd.to_datetime([x["t"] for x in bars], unit="s", utc=True).year.to_numpy()
    oof = {m: np.full(len(d), np.nan) for m in MODELS}
    say(f"{'評価する年':<10}{'件数':>6}{'除外':>6}" + "".join(f"{m + ' LL':>10}" for m in MODELS))
    for Y, tr, te, n_purged in folds(d, bars_year):
        ll = []
        for m, preds in MODELS.items():
            Xtr, Xte = design(tr, te, preds)
            fit = sm.GLM(tr["y"], Xtr, family=sm.families.Binomial()).fit()
            p = np.clip(fit.predict(Xte), 1e-9, 1 - 1e-9)
            oof[m][te.index] = p
            ll.append(-np.mean(te["y"] * np.log(p) + (1 - te["y"]) * np.log(1 - p)))
        say(f"{Y:<10}{len(te):>6}{n_purged:>6}" + "".join(f"{x:>10.4f}" for x in ll))
    say()

    y = d["y"].to_numpy()
    ll = {m: -(y * np.log(p) + (1 - y) * np.log(1 - p)) for m, p in oof.items()}
    say(f"交差検証の予測による評価（{len(d)}件、+1R到達 {y.sum()}件・{y.mean():.1%}）")
    say(f"{'モデル':<8}{'指標の数':>6}{'Log Loss':>10}{'Brier':>9}{'AUC':>8}   ΔLog Loss（対 M0、95%CI）")
    for m, preds in MODELS.items():
        brier = np.mean((oof[m] - y) ** 2)
        a = auc(y, oof[m])
        line = f"{m:<8}{len(preds):>6}{ll[m].mean():>10.4f}{brier:>9.4f}{a:>8.3f}"
        row = dict(analysis="4b 交差検証", setting=m, n=len(d), logloss=ll[m].mean(), brier=brier, auc=a)
        if m != "M0":
            delta = ll[m] - ll["M0"]
            lo, hi = boot_dates(d, lambda idx: delta[idx].mean())
            line += f"   {delta.mean():+.4f}（{lo:+.4f}〜{hi:+.4f}）"
            row.update(dlogloss=delta.mean(), dll_lo=lo, dll_hi=hi, passed=int(hi < 0))
        say(line)
        rows.append(row)
    say()

    say("予測確率の5分位ごとの +1R到達率と、上位20%−下位20%（実用上意味のある効果：5ポイント以上）")
    for m in MODELS:
        rates, diff, (lo, hi) = top_bottom(d, oof[m])
        say(f"{m:<8}" + " ".join(f"{x:.1%}" for x in rates) + f"   {diff * 100:+.1f}pt（{lo * 100:+.1f}〜{hi * 100:+.1f}）")
        next(r for r in rows if r["analysis"] == "4b 交差検証" and r["setting"] == m).update(
            top_bottom=diff, tb_lo=lo, tb_hi=hi)
    say()

    r1 = next(r for r in rows if r["analysis"] == "4b 交差検証" and r["setting"] == "M1")
    say("## 判定")
    if r1["dll_hi"] < 0:
        say(f"M1 の Log Loss は M0 より小さく、差の95%信頼区間の上限（{r1['dll_hi']:+.4f}）が0未満 → 関門を通過")
        say("（指標に予測の情報がある）。4c（モデルの修正）に進める")
    else:
        say(f"M1 − M0 の Log Loss の差の95%信頼区間の上限（{r1['dll_hi']:+.4f}）が0以上 → 関門を通過しない")
        say("（9指標を加えても、学習に使っていない年の予測は共変量だけのモデルより良くならない）")
    tb = r1["top_bottom"]
    say(f"M1 の上位20%−下位20%：{tb * 100:+.1f}ポイント → 実用上意味のある効果（5ポイント）に"
        + ("届く" if tb >= 0.05 else "届かない"))


def main():
    d, dropped = load()
    say("RP-001 段階4a・4b：指標ごとの確認と関門（学習用 2015〜2022年のみ。内部確認用の成果は使わない）")
    say(f"事象 {len(d)}件（欠測で除外 {dropped}件）、+1R到達 {d['y'].sum()}件（{d['y'].mean():.1%}）、日数 {d['date'].nunique()}")
    say("成果：hit1R（スプレッド 0.35ドル）。指標は「大きいほど強い」向き、反応回数・滞在本数・接触の本数・")
    say("実体の大きさ・抜け幅は対数変換。共変量：ATR水準・時間帯（基準 NY前半）・連鎖")
    say()
    stage4a(d)
    stage4b(d)
    (RESULTS / "stage4_gate.out").write_text("\n".join(lines) + "\n")
    pd.DataFrame(rows).to_csv(RESULTS / "stage4_gate.csv", index=False, float_format="%.4f")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
