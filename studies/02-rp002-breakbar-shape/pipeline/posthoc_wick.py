"""RP-002 事後の確認：ブレイク方向のヒゲ比率に傾向があるか（2026-11-06、本人の質問を受けて。事前に決めた分析ではない）。

使い方: python3 studies/02-rp002-breakbar-shape/pipeline/posthoc_wick.py   （analysis.py の後に実行）
出力:   studies/02-rp002-breakbar-shape/results/posthoc_wick.out、studies/02-rp002-breakbar-shape/results/trials.csv に「事後」の行を追記

見るもの（学習用 2015〜2022年、成果 fx_win）：
  (1) ヒゲがとても長い（ブレイク方向のヒゲ ≥ 0.55）とそれ以外
  (2) ヒゲがほとんどない（ブレイク方向のヒゲ比率の下位30%）とそれ以外
それぞれ全体・買い・売り。(2) は共変量（ATR水準・静かさ・log 値幅・時間帯・連鎖）と実体の比率で調整したオッズ比も出す。
"""
import numpy as np
import pandas as pd
import statsmodels.api as sm
from analysis import SESSIONS, diff_rest_minus_flag
from common import RESULTS, TABLE

lines, rows = [], []


def say(s=""):
    lines.append(s)


def adjusted_or(d, flag, extra=()):
    X = pd.DataFrame({"flag": flag.astype(float), "atr_level": d["atr_level"], "quiet": d["quiet"],
                      "lsize": np.log(d["size"]), "chain": d["chain"]})
    for c in extra:
        X[c] = d[c]
    for s in SESSIONS:
        X["s_" + s] = (d["session"] == s).astype(float)
    fit = sm.GLM(d["fx_win"], sm.add_constant(X), family=sm.families.Binomial()).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d["date"])[0]})
    ci = np.exp(fit.conf_int().loc["flag"])
    return np.exp(fit.params["flag"]), ci[0], ci[1]


def main():
    d = pd.read_csv(TABLE)
    assert d["year"].max() <= 2022
    cut30 = d["wick_brk"].quantile(0.30)
    say("RP-002 事後の確認：ブレイク方向のヒゲ比率（事前に決めた分析ではない。学習用 2015〜2022年）")
    say(f"成果 fx_win（+1×ATR(形成時間) が −1 より先）。差は「該当 − それ以外」（負なら該当が悪い）")
    say()
    for key, label, f in [("long_wick", "ヒゲがとても長い（≥ 0.55）", lambda x: x["wick_brk"] >= 0.55),
                          ("no_wick", f"ヒゲがほとんどない（下位30%、≤ {cut30:.3f}）", lambda x: x["wick_brk"] <= cut30)]:
        say(f"## {label}")
        for name, sub in [("全体", d), ("買い", d[d["dir"] == "long"]), ("売り", d[d["dir"] == "short"])]:
            sub = sub.reset_index(drop=True)
            m = f(sub).to_numpy()
            diff, (lo, hi) = diff_rest_minus_flag(sub, m)
            say(f"  {name}：該当 {m.sum()}件 {sub['fx_win'][m].mean():.1%}、それ以外 {sub['fx_win'][~m].mean():.1%}、"
                f"差 {-diff * 100:+.1f}pt（95%CI {-hi * 100:+.1f}〜{-lo * 100:+.1f}）")
            rows.append(dict(analysis="事後 ヒゲ比率", setting=f"{key}/{name}", n=len(sub),
                             result=f"flag-rest={-diff * 100:+.1f}pt [{-hi * 100:+.1f},{-lo * 100:+.1f}]; n_flag={m.sum()}"))
        m = f(d).to_numpy()
        o, l, h = adjusted_or(d, m)
        say(f"  共変量で調整したオッズ比：{o:.2f}（95%CI {l:.2f}〜{h:.2f}）")
        rows.append(dict(analysis="事後 ヒゲ比率", setting=f"{key}/調整", n=len(d), result=f"OR={o:.2f} [{l:.2f},{h:.2f}]"))
        if key == "no_wick":
            o2, l2, h2 = adjusted_or(d, m, extra=("body_r",))
            say(f"  さらに実体の比率で調整：{o2:.2f}（95%CI {l2:.2f}〜{h2:.2f}）")
            r = np.corrcoef(d["wick_brk"], d["body_r"])[0, 1]
            say(f"  ブレイク方向のヒゲ比率と実体の比率の相関 r = {r:.2f}")
            rows.append(dict(analysis="事後 ヒゲ比率", setting=f"{key}/調整+実体", n=len(d),
                             result=f"OR={o2:.2f} [{l2:.2f},{h2:.2f}]"))
        say()
    (RESULTS / "posthoc_wick.out").write_text("\n".join(lines) + "\n")
    import json
    (RESULTS / "posthoc_wick.json").write_text(json.dumps(dict(cut30=float(cut30), rows=rows), ensure_ascii=False, indent=1))
    tr = pd.read_csv(RESULTS / "trials.csv")
    tr = tr[~tr["analysis"].astype(str).str.startswith("事後")]
    new = pd.DataFrame(rows)
    new.insert(0, "trial", range(len(tr) + 1, len(tr) + len(new) + 1))
    pd.concat([tr, new]).to_csv(RESULTS / "trials.csv", index=False)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
