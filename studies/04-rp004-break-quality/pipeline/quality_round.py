"""RP-004 段階1：続伸する形のすり合わせの回答を集計し、規則の候補と本人の判断の一致を見る。成果のデータは使わない。

使い方: python3 studies/04-rp004-break-quality/pipeline/quality_round.py --round 2   （第1〜2回をまとめて集計）
出力:   studies/04-rp004-break-quality/results/quality_review/round<N>_analysis.out

規則の候補（どれも「続伸しない形」と判定する条件。そうでなければ「続伸する形」）：
  R1  ブレイク方向のヒゲ ＞ 実体（wick_brk > body_r）、または 値幅 < 0.4×ATR
  R2  ブレイク方向のヒゲ ≥ 0.5（値幅に対する比）、または 値幅 < 0.4×ATR
  R3  R1 と R2 のどちらか
  R4  ブレイク方向のヒゲ（ATR）≥ 2 ×（終値 − AOIの価格）（ATR）、または 実体 < 0.2×ATR（第2回の後に作成）
「AOIそのものに違和感」「ブレイクはもっと前の足」のタグ（第3回から）や、同じ趣旨のメモがある事象は、形以外の理由として、
それを除いた一致率も示す。
一致率は「迷う」を除いて計算する。
"""
import argparse

import pandas as pd
from common import RESULTS

D = RESULTS / "quality_review"
SMALL = 0.4

RULES = {
    "R1": lambda x: (x["wick_brk"] > x["body_r"]) | (x["size"] < SMALL),
    "R2": lambda x: (x["wick_brk"] >= 0.5) | (x["size"] < SMALL),
    "R3": lambda x: (x["wick_brk"] > x["body_r"]) | (x["wick_brk"] >= 0.5) | (x["size"] < SMALL),
    "R4": lambda x: (x["wick_brk"] * x["size"] / x["pen_mid"] >= 2.0) | (x["body_r"] * x["size"] < 0.2),
    "R5": lambda x: (x["wick_brk"] * x["size"] / x["pen_mid"] >= 2.0) | (x["body_r"] * x["size"] < 0.25),
    "R6": lambda x: (x["wick_brk"] * x["size"] / x["pen_mid"] >= 2.0) | (x["body_r"] * x["size"] < 0.25) | (x["pen_mid"] < 0.5),
}
# 形以外の理由（第2回のメモで判断。第3回からはタグ）
OTHER_IDS = {"k2-q20", "k2-q24", "k2-q26", "k2-q27", "k2-q28"}
OTHER_TAGS = ("AOIそのものに違和感", "ブレイクはもっと前の足")


def load(r):
    k = pd.read_csv(D / f"round{r}_key.csv")
    a = pd.read_csv(D / f"round{r}_answers.csv")
    m = k.merge(a, on="id")
    m["round"] = r
    return m


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--round", type=int, required=True)
    a = ap.parse_args()
    m = pd.concat([load(r) for r in range(1, a.round + 1)], ignore_index=True)
    rep = m[m.get("repeat_of", pd.Series(index=m.index, dtype=object)).notna()] if "repeat_of" in m.columns else m.iloc[:0]
    if len(rep):
        prev = m.set_index("id")["verdict"]
        rep = rep.assign(v_prev=rep["repeat_of"].map(prev))
        both = rep[(rep["v_prev"] != "maybe") & (rep["verdict"] != "maybe")]
        retest = [f"判断の再現性（再出題 {len(rep)}件）：3択で同じ答え {int((rep['v_prev'] == rep['verdict']).sum())}/{len(rep)}、"
                  f"どちらも迷うでない {len(both)}件の2択で同じ {int((both['v_prev'] == both['verdict']).sum())}/{len(both)}",
                  "  " + "、".join(f"{r.repeat_of}:{r.v_prev}→{r.verdict}" for r in rep.itertuples()), ""]
        m = m[m["id"].isin(rep["id"]) == False]          # 規則の一致は、初めて見た足の答えで数える
    else:
        retest = []
    out = [f"続伸する形のすり合わせ：第1〜{a.round}回 計{len(m)}件（再出題を除く）"] + retest
    for r, g in m.groupby("round"):
        vc = g["verdict"].value_counts()
        out.append(f"  第{r}回：続伸する形 {vc.get('ok', 0)}・続伸しない形 {vc.get('ng', 0)}・迷う {vc.get('maybe', 0)}")
    out.append("")
    x = m[m["verdict"] != "maybe"].copy()
    ans_ng = x["verdict"] == "ng"
    out.append("規則の候補と本人の判断の一致（迷うを除く）")
    for name, f in RULES.items():
        pred = f(x)
        line = f"  {name}: 全体 {int((pred == ans_ng).sum())}/{len(x)} = {(pred == ans_ng).mean():.0%}"
        for r, g in x.groupby("round"):
            pg = f(g)
            line += f"  / 第{r}回 {int((pg == (g['verdict'] == 'ng')).sum())}/{len(g)}"
        out.append(line)
    other = x["id"].isin(OTHER_IDS) | x["tags"].fillna("").str.contains("|".join(OTHER_TAGS))
    out.append(f"形以外の理由の事象（{int(other.sum())}件）を除いた一致")
    for name, f in RULES.items():
        pred = f(x)
        out.append(f"  {name}: {int((pred == ans_ng)[~other].sum())}/{int((~other).sum())}")
    g = x[x["round"] == a.round]
    for col in [c for c in ("pred_r1", "pred_r2", "pred_r4", "pred_r5", "pred_r6") if c in g.columns and g[c].notna().all()]:
        out.append(f"  回答前に記録した {col}（第{a.round}回）：{int((g[col] == (g['verdict'] == 'ng')).sum())}/{len(g)}")
    out.append("")
    out.append("事象ごと（形の数値：ブレイク方向のヒゲ・反対側のヒゲ・実体 は値幅に対する比、値幅は ATR 比）")
    cols = ["round", "id", "layer", "dir", "verdict", "wick_brk", "wick_opp", "body_r", "size", "pen_mid", "tags", "note"]
    for _, r in m.sort_values(["verdict", "wick_brk"]).iterrows():
        out.append("  " + " ".join(f"{r[c]:.2f}" if isinstance(r[c], float) and c not in ("tags", "note") else
                                   ("" if pd.isna(r[c]) else str(r[c])) for c in cols))
    (D / f"round{a.round}_analysis.out").write_text("\n".join(out) + "\n")
    print("\n".join(out[:12]))


if __name__ == "__main__":
    main()
