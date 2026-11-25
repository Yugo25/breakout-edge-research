"""第8.5版の準備：線の性質（はみ出し・離れた深さ・空白）は、1h足の確定ブレイクのあとの成果と関係するか（探索期間のみ）。

5分足の検証（exec_5m_focus.py §3）では、線に届いた直後の成果が「はみ出しのない線」「深く離れて戻った線」で高かった。
本人の方針は 1h足の確定ブレイクを待つこと（決定 No.21）なので、同じ特徴量を、確定ブレイク（第8.4版の事象）の
終値から ±1ATR の枠（スプレッドなし）と、RR 1:1 の Net R（スプレッド込み）で確かめる。

使い方: python3 studies/06-aoi-v8-detection/pipeline/v85_prep.py   （diagnose_v84.py を XAUUSD・EURUSD で実行した後）
出力:   studies/06-aoi-v8-detection/results/v85_prep/summary.out
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/v85_prep"
OUT.mkdir(parents=True, exist_ok=True)
SETS = (("XAUUSD", "v84_diag_events.csv", "net1_s0.35"), ("EURUSD", "v84_diag_events_eurusd.csv", "net1_s8e-05"))
FEATS = (("pokes", "はみ出した足の数"), ("dep_last", "最後の反応のあと線から離れた深さ"), ("gap_last", "最後の反応からブレイク足までの本数"),
         ("points", "独立した点の数"), ("rebounds", "反発の回数"), ("formation", "形成の本数"), ("amp", "形成中に線からいちばん離れた幅"))


def main():
    rng = np.random.default_rng(LT.SEED)
    out = []
    A = pd.concat([pd.read_csv(ROOT / "work/aoi_v8" / f)[["date", "year", "br_1_1", c] + [k for k, _ in FEATS]]
                   .rename(columns={c: "net"}).assign(sym=s) for s, f, c in SETS], ignore_index=True)
    out.append("# 線の性質と、1h足の確定ブレイクのあとの成果（第8.4版の事象、探索期間のみ）")
    out.append(f"事象 {len(A):,}件（" + "・".join(f"{s} {int((A.sym == s).sum()):,}" for s, _, _ in SETS) + "）。枠＝終値から ±1ATR（スプレッドなし）。"
               "Net R＝RR 1:1、スプレッド込み。区間は日単位のブートストラップ 95%。")
    out.append("\n## 順位相関（特徴量と枠）")
    for k, nm in FEATS:
        s_ = []
        for s, g in A.groupby("sym", sort=False):
            r, p = stats.spearmanr(g[k], g["br_1_1"])
            s_.append(f"{s} ρ {r:+.3f}（p {p:.2f}）")
        out.append(f"- {nm}（{k}）: " + "  ".join(s_))
    A["deep"] = A.groupby("sym").dep_last.transform(lambda v: v > v.median())
    A["clean"] = A.pokes == 0
    out.append("\n## 区分ごと（深い＝dep_last が銘柄ごとの中央値より上）")
    for nm, q in (("全体", A.pokes >= 0), ("はみ出しなし", A.clean), ("はみ出しあり", ~A.clean), ("深い", A.deep), ("浅い", ~A.deep),
                  ("深い × はみ出しなし", A.deep & A.clean), ("浅い × はみ出しあり", ~A.deep & ~A.clean)):
        x = A[q]
        lo, hi = LT.boot_ci(x.br_1_1, x.date, rng)
        l2, h2 = LT.boot_ci(x.net, x.date, rng)
        out.append(f"- {nm}: {len(x):,}件  枠 {x.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  Net R {x.net.mean():+.3f}（{l2:+.3f}〜{h2:+.3f}）  "
                   + "・".join(f"{s} {x[x.sym == s].br_1_1.mean():+.3f}" for s, _, _ in SETS))
    (OUT / "summary.out").write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
