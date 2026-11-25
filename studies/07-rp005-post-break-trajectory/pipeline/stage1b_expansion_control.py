"""RP-005 段階1b（探索的な追加。段階1・3・4 の結果を見たあとに決めた）：
AOI のブレイクのあとの値幅の大きさ（段階1：ランダムより +0.20）は、ブレイク足が大きいこと・時間帯・ボラティリティの
水準で説明できるか。それとも AOI のブレイクであること自体に上乗せがあるか。

全群（AOI・RND・MOM、探索期間）で、拡大の指標の平均 z̄ =（z1〜z6 の平均）を、群のダミーと、ブレイク足・文脈の指標に
最小二乗で回帰する。区間は事象の日付で対にした復元抽出（2,000回）。

使い方: python3 studies/07-rp005-post-break-trajectory/pipeline/stage1b_expansion_control.py
出力:   studies/07-rp005-post-break-trajectory/results/stage1b.out
"""
import numpy as np
import pandas as pd

from common import B_EVAL, CTX_NUM, RESULTS, SEED, TABLE, Z_COLS

BAR = ["bb_size", "bb_body", "bb_wick_brk", "bb_wick_opp"]       # 線の情報が要る pen・open_below は AOI だけにあるので使わない
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def main():
    T = pd.read_csv(TABLE, low_memory=False)
    ev_date = T[T["grp"] == "AOI"].set_index(["sym", "b"])["date"]
    T["cl_date"] = T["date"]
    m = T["grp"] != "AOI"
    T.loc[m, "cl_date"] = [ev_date[(s, int(b))] for s, b in zip(T.loc[m, "sym"], T.loc[m, "event_b"])]
    T["zbar"] = T[Z_COLS].mean(axis=1)
    say("# RP-005 段階1b：AOI のブレイクのあとの値幅の大きさは、ブレイク足・文脈で説明できるか（探索的な追加）")
    say("被説明変数：z̄ = z1〜z6 の平均（log 値幅 ÷ ATR ÷ √時間）。全群・探索期間")
    specs = {
        "群だけ": [],
        "＋ブレイク足（大きさ・実体・ヒゲ）": BAR,
        "＋ブレイク足＋文脈（ATR の水準・流れ・時間帯・銘柄）": BAR + CTX_NUM + ["sess", "sym"],
    }
    rng = np.random.default_rng(SEED)
    codes = pd.factorize(T["cl_date"])[0]
    idx = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
    for lab, cols in specs.items():
        X = pd.DataFrame({"AOI": (T["grp"] == "AOI").astype(float), "MOM": (T["grp"] == "MOM").astype(float)})
        for c in cols:
            if not pd.api.types.is_numeric_dtype(T[c]):
                X = X.join(pd.get_dummies(T[c], prefix=c, drop_first=True).astype(float))
            else:
                X[c] = T[c].fillna(T[c].median())
        X.insert(0, "const", 1.0)
        A, y = X.to_numpy(), T["zbar"].to_numpy()
        beta = np.linalg.lstsq(A, y, rcond=None)[0]
        bs = []
        for _ in range(B_EVAL // 4):
            ii = np.concatenate([idx[j] for j in rng.integers(0, len(idx), len(idx))])
            bs.append(np.linalg.lstsq(A[ii], y[ii], rcond=None)[0][1:3])
        bs = np.array(bs)
        ci = np.percentile(bs, [2.5, 97.5], axis=0)
        say(f"- {lab}：AOI − RND {beta[1]:+.3f}（{ci[0, 0]:+.3f}〜{ci[1, 0]:+.3f}）、"
            f"MOM − RND {beta[2]:+.3f}（{ci[0, 1]:+.3f}〜{ci[1, 1]:+.3f}）")
    say(f"（復元抽出 {B_EVAL // 4}回。値は log の差で、+0.10 はおよそ値幅 +10%）")
    (RESULTS / "stage1b.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
