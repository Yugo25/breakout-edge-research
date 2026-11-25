"""RP-002：ブレイク足の形の探索的分析（学習用 2015〜2022年のみ）。

使い方: python3 studies/02-rp002-breakbar-shape/pipeline/analysis.py   （先に build_table.py を実行）
出力:   studies/02-rp002-breakbar-shape/results/shape.out   … 記述（§5.1）、定義の探索と年をまたぐ評価（§5.2）、判定（§5.3）、確認（§5.4）
        studies/02-rp002-breakbar-shape/results/shape.json  … ページの図に使う数値
        studies/02-rp002-breakbar-shape/results/trials.csv  … 試行の記録

方法は studies/02-rp002-breakbar-shape/plan.md に従う（結果を見る前にコミット 53f8dfe で決めた）。
"""
import json

import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import B_BOOT, RESULTS, SEED, TABLE, TRAIN_YEARS

rng = np.random.default_rng(SEED)
lines, trials, page = [], [], {}
SESSIONS = ["1_ny_close", "2_asia", "3_london", "5_ny_pm"]
DIR_JP = {"long": "買い", "short": "売り"}
NAMES = {"wick_brk": "ブレイク方向のヒゲ比率", "wick_opp": "反対側のヒゲ比率", "body_r": "実体の比率", "size": "値幅 ÷ ATR(14)"}


def say(s=""):
    lines.append(s)


def groups_of(d):
    return list(d.groupby("date").indices.values())


def boot(d, stat):
    g = groups_of(d)
    out = np.empty(B_BOOT)
    for i in range(B_BOOT):
        out[i] = stat(np.concatenate([g[j] for j in rng.integers(0, len(g), len(g))]))
    return np.percentile(out, [2.5, 97.5])


def rate_ci(d, mask):
    y, m = d["fx_win"].to_numpy(), np.asarray(mask)
    return y[m].mean(), boot(d, lambda idx: y[idx][m[idx]].mean() if m[idx].any() else np.nan)


def diff_rest_minus_flag(d, flag, col="fx_win"):
    """それ以外 − 該当 の差と、その95%信頼区間。"""
    y, f = d[col].to_numpy(), np.asarray(flag, bool)
    def stat(idx):
        yi, fi = y[idx], f[idx]
        return yi[~fi].mean() - yi[fi].mean() if fi.any() and (~fi).any() else np.nan
    return stat(np.arange(len(d))), boot(d, stat)


# ---------- 5.1 記述 ----------
def describe(d):
    say("## 5.1 記述")
    say(f"事象 {len(d)}件（買い {sum(d['dir'] == 'long')}・売り {sum(d['dir'] == 'short')}）、日数 {d['date'].nunique()}")
    say("成果 fx_win：エントリーから +1×ATR(形成時間) が −1×ATR(形成時間) より先（24本以内）")
    rows = []
    for name, sub in [("全体", d), ("買い", d[d["dir"] == "long"]), ("売り", d[d["dir"] == "short"])]:
        r, (lo, hi) = rate_ci(sub.reset_index(drop=True), np.ones(len(sub), bool))
        k = sub["fx_kind"].value_counts(normalize=True)
        say(f"  {name}：fx_win {r:.1%}（95%CI {lo:.1%}〜{hi:.1%}）。内訳 +1が先 {k.get('win', 0):.1%}・−1が先 "
            f"{k.get('lose', 0):.1%}・どちらも届かない {k.get('none', 0):.1%}")
        rows.append(dict(name=name, n=len(sub), rate=r, lo=lo, hi=hi, win=k.get("win", 0), lose=k.get("lose", 0),
                         none=k.get("none", 0)))
    page["overall"] = rows
    bench = ((d["a_f"] - 0.35) / (2 * d["a_f"])).clip(0, 1).mean()
    say(f"  目安：ドリフトのないランダムウォークで、スプレッド 0.35ドルだけを考えたときの +1 が先の確率の平均 {bench:.1%}"
        "（（ATR(形成時間) − スプレッド）÷（2 × ATR(形成時間)））")
    page["bench"] = bench
    say("形の分布（中央値・四分位）：" + "、".join(
        f"{NAMES[c]} {d[c].median():.2f}（{d[c].quantile(.25):.2f}〜{d[c].quantile(.75):.2f}）" for c in NAMES))
    say(f"実体の向きがブレイクと逆の足：{d['against'].sum()}件（{d['against'].mean():.1%}）")
    say()

    say("### 形の三角図（実体の比率 × ブレイク方向のヒゲ比率、0.2刻み。残りが反対側のヒゲ）")
    cells = []
    bi = np.minimum((d["body_r"] / 0.2).astype(int), 4)
    wi = np.minimum((d["wick_brk"] / 0.2).astype(int), 4)
    say(f"{'実体＼ヒゲ':<10}" + "".join(f"{f'{j * .2:.1f}〜':>16}" for j in range(5)))
    for i in range(5):
        cells_txt = ""
        for j in range(5):
            m = (bi == i) & (wi == j)
            if i + j > 4 or m.sum() == 0:
                cells_txt += f"{'':>16}"
                continue
            r = d.loc[m, "fx_win"].mean()
            cells_txt += f"{f'{r:.0%}（{m.sum()}件）':>16}"
            cells.append(dict(i=i, j=j, n=int(m.sum()), rate=r,
                              long=float(d.loc[m & (d['dir'] == 'long'), 'fx_win'].mean()) if (m & (d['dir'] == 'long')).any() else None,
                              short=float(d.loc[m & (d['dir'] == 'short'), 'fx_win'].mean()) if (m & (d['dir'] == 'short')).any() else None))
        say(f"{f'{i * .2:.1f}〜':<10}" + cells_txt)
    page["cells"] = cells
    say()

    say("### 10分位ごとの fx_win（小 → 大）と、上位10% − 下位10%（95%CI）")
    dec = {}
    for c in NAMES:
        dec[c] = {}
        for name, sub in [("全体", d), ("買い", d[d["dir"] == "long"]), ("売り", d[d["dir"] == "short"])]:
            sub = sub.reset_index(drop=True)
            q = pd.qcut(sub[c].rank(method="first"), 10, labels=False).to_numpy()
            rates = [sub["fx_win"].to_numpy()[q == k].mean() for k in range(10)]
            y = sub["fx_win"].to_numpy()
            stat = lambda idx: y[idx][q[idx] == 9].mean() - y[idx][q[idx] == 0].mean()
            diff, (lo, hi) = stat(np.arange(len(sub))), boot(sub, stat)
            edges = [float(sub[c].quantile(k / 10)) for k in range(11)]
            dec[c][name] = dict(rates=rates, diff=diff, lo=lo, hi=hi, edges=edges)
            say(f"  {NAMES[c]:<14} {name}：" + " ".join(f"{x:.0%}" for x in rates)
                + f"   {diff * 100:+.1f}pt（{lo * 100:+.1f}〜{hi * 100:+.1f}）")
            trials.append(dict(analysis="5.1 10分位", setting=f"{c}/{name}", n=len(sub),
                               result=f"top10-bottom10={diff * 100:+.1f}pt [{lo * 100:+.1f},{hi * 100:+.1f}]"))
    page["deciles"] = dec
    say()


# ---------- 5.2 定義の探索 ----------
def definitions():
    defs = [("A", f"実体の比率 ≤ {c:.2f}", lambda x, c=c: x["body_r"] <= c) for c in np.arange(0.10, 0.501, 0.05)]
    defs += [("B", f"ブレイク方向のヒゲ ≥ {c:.2f}", lambda x, c=c: x["wick_brk"] >= c) for c in np.arange(0.20, 0.601, 0.05)]
    defs += [("C", f"実体 ≤ {c1:.1f} かつ ブレイク方向のヒゲ ≥ {c2:.1f}",
              lambda x, c1=c1, c2=c2: (x["body_r"] <= c1) & (x["wick_brk"] >= c2))
             for c1 in (0.2, 0.3, 0.4) for c2 in (0.2, 0.3, 0.4)]
    assert len(defs) == 27
    return defs


def best_def(d, defs):
    """該当が5%以上の定義のうち、（それ以外 − 該当）の fx_win の差が最大のもの。"""
    best, table = None, []
    for k, (fam, name, f) in enumerate(defs):
        m = f(d).to_numpy()
        share = m.mean()
        diff = d["fx_win"][~m].mean() - d["fx_win"][m].mean() if 0 < share < 1 else np.nan
        ok = share >= 0.05
        table.append(dict(k=k, fam=fam, name=name, share=share, n=int(m.sum()), diff=diff, eligible=ok))
        if ok and (best is None or diff > best[1]):
            best = (k, diff)
    return best[0], table


def search(d):
    say("## 5.2 「勝てない形」の定義を探す（27通り、該当5%以上）")
    defs = definitions()
    k_all, table = best_def(d, defs)
    say("学習用8年すべてでの各定義（参考。探した楽観を含む）：")
    for r in table:
        mark = " ←最大" if r["k"] == k_all else ""
        say(f"  {r['fam']} {r['name']:<34} 該当 {r['n']:>4}件（{r['share']:.1%}） 差 {r['diff'] * 100:+.1f}pt"
            + ("" if r["eligible"] else "（5%未満）") + mark)
        trials.append(dict(analysis="5.2 定義（全8年）", setting=r["name"], n=len(d),
                           result=f"share={r['share']:.3f}; rest-flag={r['diff'] * 100:+.1f}pt"))
    page["defs"] = [dict(fam=r["fam"], name=r["name"], share=r["share"], diff=r["diff"], eligible=bool(r["eligible"]))
                    for r in table]
    say()

    say("年をまたぐ評価：1年を外し、残り7年で定義を選んで、外した年に当てる")
    flag_oof = np.zeros(len(d), bool)
    chosen = []
    for Y in TRAIN_YEARS:
        tr, te = d[d["year"] != Y], d["year"] == Y
        k, _ = best_def(tr, defs)
        flag_oof[te.to_numpy()] = defs[k][2](d[te]).to_numpy()
        sub = d[te]
        f = defs[k][2](sub).to_numpy()
        dy = sub["fx_win"][~f].mean() - sub["fx_win"][f].mean() if f.any() else np.nan
        chosen.append(dict(year=Y, name=defs[k][1], n=len(sub), flagged=int(f.sum()), diff=dy))
        say(f"  {Y}：選んだ定義「{defs[k][1]}」 外した年で該当 {f.sum()}/{len(sub)}件、差 {dy * 100:+.1f}pt")
    diff, (lo, hi) = diff_rest_minus_flag(d, flag_oof)
    r_flag, r_rest = d["fx_win"][flag_oof].mean(), d["fx_win"][~flag_oof].mean()
    say(f"外した年をまとめると：該当 {flag_oof.sum()}件の fx_win {r_flag:.1%}、それ以外 {r_rest:.1%}、"
        f"差 {diff * 100:+.1f}pt（95%CI {lo * 100:+.1f}〜{hi * 100:+.1f}）")
    trials.append(dict(analysis="5.2 年をまたぐ評価", setting="選んだ定義を外した年に適用", n=len(d),
                       result=f"rest-flag={diff * 100:+.1f}pt [{lo * 100:+.1f},{hi * 100:+.1f}]",
                       passed=int(lo > 0 and diff >= 0.05)))
    page["oof"] = dict(chosen=chosen, n_flag=int(flag_oof.sum()), r_flag=r_flag, r_rest=r_rest, diff=diff, lo=lo, hi=hi)
    say()
    return defs, k_all, diff, lo


def confirm(d, defs, k):
    fam, name, f = defs[k]
    flag = f(d).to_numpy()
    say(f"## 5.4 確認（判定には使わない）：8年すべてで選んだ定義「{name}」")
    full, (lo, hi) = diff_rest_minus_flag(d, flag)
    say(f"全体：該当 {flag.sum()}件 fx_win {d['fx_win'][flag].mean():.1%}、それ以外 {d['fx_win'][~flag].mean():.1%}、"
        f"差 {full * 100:+.1f}pt（95%CI {lo * 100:+.1f}〜{hi * 100:+.1f}。探した楽観を含む）")
    by = []
    for dr in ("long", "short"):
        sub = d[d["dir"] == dr].reset_index(drop=True)
        fs = f(sub).to_numpy()
        df, (l2, h2) = diff_rest_minus_flag(sub, fs)
        say(f"  {DIR_JP[dr]}：該当 {fs.sum()}件 {sub['fx_win'][fs].mean():.1%}、それ以外 {sub['fx_win'][~fs].mean():.1%}、"
            f"差 {df * 100:+.1f}pt（{l2 * 100:+.1f}〜{h2 * 100:+.1f}）")
        by.append(dict(dir=dr, n_flag=int(fs.sum()), r_flag=float(sub['fx_win'][fs].mean()),
                       r_rest=float(sub['fx_win'][~fs].mean()), diff=df, lo=l2, hi=h2))
        trials.append(dict(analysis="5.4 方向別", setting=f"{name}/{dr}", n=len(sub),
                           result=f"rest-flag={df * 100:+.1f}pt [{l2 * 100:+.1f},{h2 * 100:+.1f}]"))
    # 共変量で調整したロジスティック回帰
    X = pd.DataFrame({"flag": flag.astype(float), "atr_level": d["atr_level"], "quiet": d["quiet"],
                      "lsize": np.log(d["size"]), "chain": d["chain"]})
    for s in SESSIONS:
        X["s_" + s] = (d["session"] == s).astype(float)
    X = sm.add_constant(X)
    g = pd.factorize(d["date"])[0]
    fit = sm.GLM(d["fx_win"], X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": g})
    orr, ci = np.exp(fit.params["flag"]), np.exp(fit.conf_int().loc["flag"])
    say(f"共変量（ATR水準・静かさ・log 値幅・時間帯・連鎖）で調整：該当のオッズ比 {orr:.2f}（95%CI {ci[0]:.2f}〜{ci[1]:.2f}）")
    # 副次的な成果（ブレイク足否定）
    X2 = X.copy()
    X2["ldist"] = np.log(d["dist"])
    fit2 = sm.GLM(d["ext_hit1"], X2, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": g})
    or2, ci2 = np.exp(fit2.params["flag"]), np.exp(fit2.conf_int().loc["flag"])
    raw2 = d["ext_hit1"][~flag].mean() - d["ext_hit1"][flag].mean()
    fit3 = sm.GLM(d["ext_hit1"], X, family=sm.families.Binomial()).fit(cov_type="cluster", cov_kwds={"groups": g})
    or3 = np.exp(fit3.params["flag"])
    say(f"副次的な成果（ブレイク足否定より先に +1×ATR）：差 {raw2 * 100:+.1f}pt。オッズ比 距離なし {or3:.2f} → "
        f"否定までの距離で調整 {or2:.2f}（95%CI {ci2[0]:.2f}〜{ci2[1]:.2f}）")
    page["confirm"] = dict(name=name, n_flag=int(flag.sum()), r_flag=float(d['fx_win'][flag].mean()),
                           r_rest=float(d['fx_win'][~flag].mean()), diff=full, lo=lo, hi=hi, by=by,
                           or_adj=orr, or_lo=ci[0], or_hi=ci[1], sec_diff=raw2, sec_or_nodist=or3, sec_or=or2,
                           sec_lo=ci2[0], sec_hi=ci2[1])
    for nm, v in (("調整オッズ比", f"{orr:.2f} [{ci[0]:.2f},{ci[1]:.2f}]"),
                  ("副次（距離で調整）オッズ比", f"{or2:.2f} [{ci2[0]:.2f},{ci2[1]:.2f}]")):
        trials.append(dict(analysis="5.4 確認", setting=f"{name}/{nm}", n=len(d), result=v))
    say()
    return flag


def main():
    d = pd.read_csv(TABLE)
    assert d["year"].max() <= 2022
    say("RP-002：ブレイク足の形（学習用 2015〜2022年のみ。内部確認用・確認期間・保留期間の成果は使わない）")
    say()
    describe(d)
    defs, k_all, diff, lo = search(d)
    say("## 5.3 判定")
    passed = lo > 0 and diff >= 0.05
    say(f"年をまたぐ評価の差 {diff * 100:+.1f}pt、95%CI の下限 {lo * 100:+.1f}pt → "
        + ("形の情報がある（基準：下限 > 0 かつ 差 ≥ 5pt）" if passed else "形の情報は見つからない（基準：下限 > 0 かつ 差 ≥ 5pt）"))
    page["passed"] = bool(passed)
    say()
    flag = confirm(d, defs, k_all)
    page["best_name"] = defs[k_all][1]
    (RESULTS / "shape.out").write_text("\n".join(lines) + "\n")
    (RESULTS / "shape.json").write_text(json.dumps(page, ensure_ascii=False, default=float, indent=1))
    tr = pd.DataFrame(trials)
    tr.insert(0, "trial", range(1, len(tr) + 1))
    tr.to_csv(RESULTS / "trials.csv", index=False)
    d.assign(flag_best=flag.astype(int)).to_csv(TABLE, index=False, float_format="%.6g")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
