"""RP-004 段階0：第7版のAOI判定（50件）の判定。計画 §3 で事前に決めた分析だけを行う。

使い方: python3 studies/04-rp004-break-quality/pipeline/stage0_review.py
出力:   studies/04-rp004-break-quality/results/stage0_review/round1_analysis.out
通過基準：50件のうち「呼べる」が80%以上。層ごとの割合と、探索期間の構成比（D 146・N 147・U 1,274）で
重みを付けた全体の推定値も示す。
"""
import math

import pandas as pd
from common import RESULTS

D = RESULTS / "stage0_review"
WEIGHT = dict(D=146, N=147, U=1274)        # 探索期間の事象の構成（make_round.py --strata v7 の出力）


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    m = pd.read_csv(D / "round1_key.csv").merge(pd.read_csv(D / "round1_answers.csv"), on="id")
    assert len(m) == 50
    ok = int((m["verdict"] == "ok").sum())
    lo, hi = wilson(ok, 50)
    out = [f"AOI判定（第7版の点検、50件）：呼べる {ok}・呼べない {int((m['verdict'] == 'ng').sum())}・迷う {int((m['verdict'] == 'maybe').sum())}",
           f"「呼べる」の割合 {ok / 50:.0%}（95%信頼区間 {lo:.0%}〜{hi:.0%}）。基準 80% 以上 → {'通過' if ok / 50 >= 0.8 else '不通過'}", ""]
    est = 0.0
    for s in ["D", "N", "U"]:
        g = m[m["stratum"] == s]
        r = (g["verdict"] == "ok").mean()
        est += r * WEIGHT[s] / sum(WEIGHT.values())
        out.append(f"  層 {s}: 呼べる {int((g['verdict'] == 'ok').sum())}/{len(g)}（{r:.0%}）")
    out.append(f"  探索期間の構成比で重みを付けた推定：{est:.0%}")
    out.append("")
    out.append("「呼べない」「迷う」とメモ")
    for _, x in m.iterrows():
        note = x["note"] if isinstance(x["note"], str) else ""
        if x["verdict"] != "ok" or note:
            tags = x["tags"] if isinstance(x["tags"], str) else ""
            out.append(f"  {x['id']} 層{x['stratum']} {x['dir']:5s} 反応{x['n_react']} 形成{x['formation']} 密集{x['density_atr']:.2f} "
                       f"→ {dict(ok='呼べる', ng='呼べない', maybe='迷う')[x['verdict']]}  {tags} {note}")
    (D / "round1_analysis.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
