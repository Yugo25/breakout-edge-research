"""RP-003 §5b.4：ブレイク判定 第3回（最終確認）の判定。事前に決めた分析だけを行う。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/final_check.py
入力:   studies/03-rp003-break-confirmation/results/break_review/round3_key.csv（回答の前にコミットした規則の判定 pred_v1b）・round3_answers.csv
出力:   studies/03-rp003-break-confirmation/results/break_review/round3_analysis.out、round3_analysis.json

一致率は「迷う」を除いて計算する（通過基準：80%以上）。95%信頼区間は Wilson の方法。
第6版の判定（v6_this_bar：この足が端 + 0.1×ATR を初めて越えた足か。参考）の一致率も同じ形で示す。
"""
import json
import math

import pandas as pd
from common import RESULTS

D = RESULTS / "break_review"
PASS = 0.80


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def agree(df, col):
    x = df[df["verdict"] != "maybe"]
    k = int(((x["verdict"] == "ok").astype(int) == x[col]).sum())
    return k, len(x)


def main():
    k = pd.read_csv(D / "round3_key.csv")
    a = pd.read_csv(D / "round3_answers.csv")
    m = k.merge(a, on="id")
    assert len(m) == 50
    out, res = [], {}
    vc = m["verdict"].value_counts()
    out.append("ブレイク判定 第3回（最終確認、未見の50件）")
    out.append(f"判断：ブレイク {vc.get('ok', 0)}件・まだ {vc.get('ng', 0)}件・迷う {vc.get('maybe', 0)}件")
    out.append("")
    for col, name in [("pred_v1b", "最終確認する規則（端を越え、かつAOIの価格から 0.32×ATR 以上）"),
                      ("v6_this_bar", "第6版の規則（端 + 0.1×ATR を初めて越えた足。参考）")]:
        kk, n = agree(m, col)
        lo, hi = wilson(kk, n)
        res[col] = dict(agree=kk, n=n, rate=kk / n, ci=[lo, hi])
        out.append(f"## {name}")
        out.append(f"  一致率 {kk}/{n} = {kk / n:.1%}（95%信頼区間 {lo:.1%}〜{hi:.1%}、迷う {int((m['verdict'] == 'maybe').sum())}件を除く）")
        for s, g in m.groupby("bin"):
            ks, ns = agree(g, col)
            out.append(f"    層 {s}: {ks}/{ns}（迷う {int((g['verdict'] == 'maybe').sum())}件）")
        out.append("")
    r = res["pred_v1b"]["rate"]
    verdict = "通過（規則を固定する）" if r >= PASS else "不通過（規則を見直す）"
    res["pass"] = bool(r >= PASS)
    out.append(f"## 判定（事前の基準：一致率 {PASS:.0%} 以上）：{verdict}")
    out.append("")
    out.append("## 規則と本人の判断が食い違った事象・迷う")
    for _, x in m.sort_values(["bin", "pen_mid"]).iterrows():
        if x["verdict"] == "maybe" or (x["verdict"] == "ok") != bool(x["pred_v1b"]):
            note = x["note"] if isinstance(x["note"], str) else ""
            tags = x["tags"] if isinstance(x["tags"], str) else ""
            out.append(f"  {x['bin']} {x['id']} {x['dir']:5s} 価格からの抜け幅 {x['pen_mid']:.2f}（端から {x['pen_atr']:.2f}） "
                       f"実体 {x['body_r']:.2f} ヒゲ {x['wick_brk']:.2f} 足の大きさ {x['size']:.2f} → 規則 {'ブレイク' if x['pred_v1b'] else 'まだ'}・"
                       f"本人 {dict(ok='ブレイク', ng='まだ', maybe='迷う')[x['verdict']]}  {tags} {note}")
    y3 = m[m["bin"] == "Y3"]
    out.append("")
    out.append(f"## 遅れたブレイク（Y3）：「もっと前の足で既に抜けている」のタグ "
               f"{int(y3['tags'].fillna('').str.contains('もっと前の足').sum())}/10件")
    (D / "round3_analysis.out").write_text("\n".join(out) + "\n")
    (D / "round3_analysis.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print("\n".join(out))


if __name__ == "__main__":
    main()
