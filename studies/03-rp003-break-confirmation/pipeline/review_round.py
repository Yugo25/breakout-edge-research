"""RP-003 §5b：ブレイク判定の回答を分析する（各回の後に実行）。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/review_round.py --round 1
入力:   studies/03-rp003-break-confirmation/results/break_review/round<N>_key.csv・round<N>_answers.csv（これまでの回をすべて使う）
出力:   studies/03-rp003-break-confirmation/results/break_review/round<N>_analysis.out

見るもの：抜け幅の段階ごとの判断、ロジスティック曲線の境目、規則の候補ごとの一致率。
規則の候補：抜け幅 ≥ k、ヒゲの外側を越える、ブレイク方向のヒゲ比率 < w の組み合わせ。
抜け幅は、帯の端（上端・下端）から測るもの（pen_atr）と、AOIの価格（反応の中央値）から測るもの（pen_mid）の両方を見る。
一致率は「迷う」を除いて計算する。「迷う」の事象を規則がどう判定するかも示す。
"""
import argparse
import itertools
import json

import numpy as np
import pandas as pd
import statsmodels.api as sm
from common import RESULTS

D = RESULTS / "break_review"


def load(upto):
    frames = []
    for r in range(1, upto + 1):
        k = pd.read_csv(D / f"round{r}_key.csv")
        a = pd.read_csv(D / f"round{r}_answers.csv")
        price = {x["id"]: x["price"] for x in json.loads((D / f"round{r}_items.json").read_text())}
        k["zone_price"] = k["id"].map(price)
        sgn = np.where(k["dir"] == "long", 1, -1)
        edge = np.where(sgn == 1, k["zone_top"], k["zone_bot"])
        k["pen_mid"] = k["pen_atr"] + (edge - k["zone_price"]) * sgn / k["atr"]   # AOIの価格から測った抜け幅
        frames.append(k.merge(a, on="id").assign(round=r))
    return pd.concat(frames, ignore_index=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    a = ap.parse_args()
    d = load(a.round)
    L = []
    say = L.append
    say(f"ブレイク判定の分析（第1〜{a.round}回、{len(d)}件）")
    say(f"判断：ブレイク {sum(d.verdict == 'ok')}件・まだ {sum(d.verdict == 'ng')}件・迷う {sum(d.verdict == 'maybe')}件")
    say("")
    say("## 抜け幅の段階ごとの判断")
    tab = d.groupby("bin").verdict.value_counts().unstack(fill_value=0)
    for b, row in tab.iterrows():
        say(f"  {b:<9} ブレイク {row.get('ok', 0)}・まだ {row.get('ng', 0)}・迷う {row.get('maybe', 0)}")
    say("")
    dec = d[d.verdict != "maybe"].copy()
    y = (dec.verdict == "ok").astype(int)
    for col, nm in (("pen_atr", "帯の端から"), ("pen_mid", "AOIの価格から")):
        try:
            fit = sm.Logit(y, sm.add_constant(dec[[col]])).fit(disp=0)
            b0, b1 = fit.params
            say(f"## ロジスティック曲線（{nm}測った抜け幅だけ、迷うを除く {len(dec)}件）：五分五分になる抜け幅 {-b0 / b1:.2f}×ATR")
        except Exception as e:      # 完全に分かれると推定できない
            say(f"## ロジスティック曲線（{nm}）：推定できない（{type(e).__name__}。判断が抜け幅で完全に分かれている可能性）")
    say("")
    say("## 規則の候補と一致率（迷うを除く）")
    say("  候補：抜け幅 ≥ k かつ（ヒゲの外側を越える）かつ ブレイク方向のヒゲ比率 < w")
    rows = []
    mb = d[d.verdict == "maybe"]
    for ref, k, outer, w in itertools.product(["pen_atr", "pen_mid"], [0.1, 0.2, 0.25, 0.3, 0.35, 0.4, 0.5],
                                              [False, True], [1.01, 0.5, 0.45, 0.4, 0.35]):
        rule = lambda x: (x[ref] >= k) & ((x.beyond_outer == 1) | (not outer)) & (x.wick_brk < w)
        agree = (rule(dec).astype(int) == y).mean()
        rows.append(dict(ref=ref, k=k, outer=outer, w=w, agree=agree, n=len(dec), maybe_as_break=int(rule(mb).sum())))
    r = pd.DataFrame(rows).sort_values(["agree", "w", "k"], ascending=[False, False, True])
    v6 = r[(r.ref == "pen_atr") & (r.k == 0.1) & (~r.outer) & (r.w > 1)].iloc[0]
    say(f"  今の規則（抜け幅 > 0.1、外側・ヒゲの条件なし）：一致率 {v6.agree:.0%}")
    for _, x in r.head(16).iterrows():
        say(f"  {'帯の端' if x.ref == 'pen_atr' else 'AOIの価格'}からの抜け幅 ≥ {x.k:.2f}" + ("・外側を越える" if x.outer else "") + (f"・ヒゲ < {x.w:.2f}" if x.w < 1 else "")
            + f"：一致率 {x.agree:.0%}（迷う{sum(d.verdict == 'maybe')}件のうち、規則がブレイクとするもの {x.maybe_as_break}件）")
    say("")
    say("## 事象ごと（抜け幅の順）")
    for _, x in d.sort_values("pen_atr").iterrows():
        say(f"  {x.id} {x.dir:<5} 抜け幅 {x.pen_atr:.2f}（価格から {x.pen_mid:.2f}） 外側 {'越える' if x.beyond_outer else '越えない'}（{x.outer_gap_atr:+.2f}） "
            f"実体 {x.body_r:.2f} ブレイク方向のヒゲ {x.wick_brk:.2f} → {x.verdict}  {'' if pd.isna(x.note) else x.note}")
    (D / f"round{a.round}_analysis.out").write_text("\n".join(L) + "\n")
    print("\n".join(L))


if __name__ == "__main__":
    main()
