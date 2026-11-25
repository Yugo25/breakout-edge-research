"""RP-004 §4.6：続伸する形の最終確認（未見の50件）の判定。事前に決めた分析だけを行う。

使い方: python3 studies/04-rp004-break-quality/pipeline/quality_final.py
出力:   studies/04-rp004-break-quality/results/quality_review/round5_analysis.out、round5_analysis.json
基準：「迷う」を除いて、回答前に記録した R4 の判定（pred_r4）との一致率 80%以上、かつ Cohen の κ 0.60以上。
あわせて、形以外の理由のタグを除いた一致率と κ を示す。95%信頼区間は Wilson（一致率）と、事象の復元抽出 2,000回（κ）。
"""
import json
import math

import numpy as np
import pandas as pd
from common import RESULTS, SEED

D = RESULTS / "quality_review"
OTHER_TAGS = ("AOIそのものに違和感", "ブレイクはもっと前の足", "抜け幅が足りない（ブレイクとは言いにくい）")


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def kappa(a, b):
    a, b = np.asarray(a), np.asarray(b)
    po = (a == b).mean()
    pe = a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean())
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def summary(x, label, rng):
    y = (x["verdict"] == "ng").astype(int).to_numpy()
    p = x["pred_r4"].astype(int).to_numpy()
    k, n = int((y == p).sum()), len(x)
    lo, hi = wilson(k, n)
    kap = kappa(p, y)
    bs = [kappa(p[i], y[i]) for i in (rng.integers(0, n, n) for _ in range(2000))]
    klo, khi = np.nanpercentile(bs, [2.5, 97.5])
    tab = pd.crosstab(pd.Series(p, name="R4（1=続伸しない形）"), pd.Series(y, name="本人（1=続伸しない形）"))
    return dict(label=label, agree=k, n=n, rate=k / n, ci=[lo, hi], kappa=kap, kappa_ci=[float(klo), float(khi)]), tab


def main():
    m = pd.read_csv(D / "round5_key.csv").merge(pd.read_csv(D / "round5_answers.csv"), on="id")
    assert len(m) == 50
    rng = np.random.default_rng(SEED)
    vc = m["verdict"].value_counts()
    out = [f"続伸する形 最終確認（未見の50件、R4 の判定で 25/25）：続伸する形 {vc.get('ok', 0)}・続伸しない形 {vc.get('ng', 0)}・迷う {vc.get('maybe', 0)}",
           "迷うの内訳（R4 の判定）：" + ", ".join(f"{k} {v}" for k, v in m[m['verdict'] == 'maybe']['pred_r4'].value_counts().items()), ""]
    x = m[m["verdict"] != "maybe"]
    other = x["tags"].fillna("").str.contains("|".join(OTHER_TAGS))
    res = {}
    for name, sub in [("主（迷うを除く全件）", x), ("形以外の理由のタグを除く", x[~other])]:
        r, tab = summary(sub, name, rng)
        res[name] = r
        out.append(f"## {name}")
        out.append(f"  一致 {r['agree']}/{r['n']} = {r['rate']:.1%}（95%信頼区間 {r['ci'][0]:.1%}〜{r['ci'][1]:.1%}）")
        out.append(f"  κ = {r['kappa']:.2f}（95%信頼区間 {r['kappa_ci'][0]:.2f}〜{r['kappa_ci'][1]:.2f}）")
        out.append("  " + tab.to_string().replace("\n", "\n  "))
        out.append("")
    main_r = res["主（迷うを除く全件）"]
    passed = main_r["rate"] >= 0.80 and main_r["kappa"] >= 0.60
    res["pass"] = bool(passed)
    out.append(f"## 判定（事前の基準：一致率 80%以上 かつ κ 0.60以上）：{'通過（R4 を固定する）' if passed else '不通過'}")
    out.append("")
    out.append("## 食い違い・迷う")
    for _, r in m.iterrows():
        if r["verdict"] == "maybe" or (r["verdict"] == "ng") != bool(r["pred_r4"]):
            note = r["note"] if isinstance(r["note"], str) else ""
            tags = r["tags"] if isinstance(r["tags"], str) else ""
            out.append(f"  {r['id']} R4={'続伸しない' if r['pred_r4'] else '続伸する'} 本人={dict(ok='続伸する', ng='続伸しない', maybe='迷う')[r['verdict']]} "
                       f"比 {r['ratio']:.2f} 実体 {r['body_atr']:.2f} 抜け幅 {r['pen_mid']:.2f} 値幅 {r['size']:.2f}  {tags} {note}")
    (D / "round5_analysis.out").write_text("\n".join(out) + "\n")
    (D / "round5_analysis.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print("\n".join(out))


if __name__ == "__main__":
    main()
