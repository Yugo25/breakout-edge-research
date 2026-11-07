"""RP-004 段階1：続伸する形のすり合わせの回答を集計し、規則の候補と本人の判断の一致を見る。成果のデータは使わない。

使い方: python3 pipelines/rp004/quality_round.py --round 2   （第1〜2回をまとめて集計）
出力:   results/rp004/quality_review/round<N>_analysis.out

規則の候補（どれも「続伸しない形」と判定する条件。そうでなければ「続伸する形」）：
  R1  ブレイク方向のヒゲ ＞ 実体（wick_brk > body_r）、または 値幅 < 0.4×ATR
  R2  ブレイク方向のヒゲ ≥ 0.5（値幅に対する比）、または 値幅 < 0.4×ATR
  R3  R1 と R2 のどちらか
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
}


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
    out = [f"続伸する形のすり合わせ：第1〜{a.round}回 計{len(m)}件"]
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
    if "pred_r1" in m.columns:
        g = x[x["round"] == a.round]
        out.append(f"  回答前に記録した R1 の判定（第{a.round}回）：{int((g['pred_r1'] == (g['verdict'] == 'ng')).sum())}/{len(g)}")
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
