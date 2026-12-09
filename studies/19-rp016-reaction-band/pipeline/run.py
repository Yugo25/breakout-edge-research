"""RP-016：線での反応から測る注文の帯（反応の足の数・出来高・ヒゲの最上端）を、RP-014 の事象に足す（探索期間のみ）。
計画：studies/19-rp016-reaction-band/plan.md（結果を見る前にコミット）。
入力：work/rp014/features.csv.gz（RP-014 の run.py）。出力：work/rp016/features.csv.gz

量（買いで書く。売りは上下を反転。A＝足 b の1本前の ATR(14)、ℓ＝R6 の線）：
  反応の足 R ＝ s1〜b−1 の足のうち、高値が z 以上の足（線の帯に届いた足）。
               z ＝ min(ℓ − 0.15A, 2つのスイングの足の高値の小さい方)。R6 はスイングの値が線から 0.5A 下まで許すので、
               R6 が反応と数えた2本は必ず含める
  n_R        ＝ R の本数
  rv_p       ＝ 足 p の出来高 ÷ 同じ UTC の時刻の、それより前の20本の出来高の平均（時間帯の差を除いた、ふだんに比べた出来高）
  V_R        ＝ R の rv_p の合計（反応に入った出来高を「ふだんの 1h 足 何本ぶん」で表す。主）
  vint       ＝ V_R ÷ n_R（反応の足1本あたりの出来高の濃さ）
  W_R        ＝ R の高値の最大（反応のヒゲの最上端。帯の上端）
  w_R        ＝ (W_R − ℓ)/A（帯の幅）
  u_W        ＝ (H_b − W_R)/A（ブレイク足の高値が、帯の上端をどれだけ越えたか。負なら帯の中で止まった）
出来高は Dukascopy の XAUUSD・EURUSD だけにある（HistData の SPXUSD は出来高が 0）。SPXUSD の V_R・vint は空にする。
"""
import gzip
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402
from breakout.data import h1_path, load_bars  # noqa: E402

ZONE = 0.15        # 線の帯：ℓ − 0.15A（ルールブック v1 の帯の幅と同じ）
VOL_N = 20         # ふだんの出来高：同じ時刻の、前の20本
VOL_SYMS = {"XAUUSD", "EURUSD"}
WORK = ROOT / "work/rp016"


def rel_volume(t, v, n=VOL_N):
    """各足の出来高 ÷ 同じ UTC の時刻の、それより前の n 本の出来高の平均（足 p 自身は含まない）。"""
    s = pd.DataFrame({"h": (np.asarray(t, np.int64) // 3600) % 24, "v": v})
    base = s.groupby("h")["v"].transform(lambda x: x.shift(1).rolling(n, min_periods=n).mean())
    with np.errstate(divide="ignore", invalid="ignore"):
        return (s["v"] / base).to_numpy()


def reaction_features(h, v_rel, b, s1, s2, ell, a):
    """買いの形の高値 h で、足 b のブレイクの反応の量。返り値 dict。"""
    idx = np.arange(s1, b)
    z = min(ell - ZONE * a, h[s1], h[s2])
    m = h[idx] >= z
    R = idx[m]
    W_R = h[R].max()
    out = dict(n_R=int(len(R)), w_R=(W_R - ell) / a, u_W=(h[b] - W_R) / a)
    rv = v_rel[R] if v_rel is not None else np.array([np.nan])
    if np.isnan(rv).any():
        out.update(V_R=np.nan, vint=np.nan)
    else:
        out.update(V_R=float(rv.sum()), vint=float(rv.sum()) / len(R))
    return out


def main():
    F = pd.read_csv(gzip.open(ROOT / "work/rp014/features.csv.gz"))
    extra = []
    for sym, g in F.groupby("sym", sort=False):
        bars = load_bars(h1_path(sym))
        t = np.array([x["t"] for x in bars], float)
        H, L, C = (np.array([x[k] for x in bars], float) for k in "hlc")
        v = np.array([x["v"] for x in bars], float)
        A = np.full(len(C), np.nan)
        A[1:] = RB._atr(H, L, C)[:-1]
        vr = rel_volume(t, v) if sym in VOL_SYMS else None
        ev = {(e["b"], 1 if e["dir"] == "long" else -1): e for e in RB.detect(bars)[0]}
        for i, b, d in zip(g.index, g.b.values, g.dir.values):
            e = ev[(b, d)]
            h = H if d == 1 else -L
            r = reaction_features(h, vr, b, e["s1"], e["s2"], d * e["L"], A[b])
            r["idx"] = i
            extra.append(r)
    X = F.join(pd.DataFrame(extra).set_index("idx"))
    WORK.mkdir(parents=True, exist_ok=True)
    with gzip.open(WORK / "features.csv.gz", "wt") as fh:
        X.to_csv(fh, index=False, float_format="%.5g")
    # 境目（成果は見ない）：強い足・出来高のある銘柄
    S = X[(X.strong == 1) & X.V_R.notna()]
    print("T", len(X), "出来高のある銘柄の T", int(X.V_R.notna().sum()), "強い足（出来高あり）", len(S),
          "Z が決まる", int(S["z_0.7_120_0"].notna().sum()))
    for c in ("V_R", "n_R", "vint", "u_W", "w_R"):
        q = np.quantile(S[c], [1 / 3, 0.5, 2 / 3])
        print(f"{c}: 3分位の境目 {q[0]:.3f}・{q[2]:.3f}  中央値 {q[1]:.3f}  最小 {S[c].min():.3f} 最大 {S[c].max():.3f}")
    print("相関（強い足）:", S[["V_R", "n_R", "vint", "u_W", "w_R", "D", "T_f", "rel"]].corr(method="spearman").round(2).to_string())


if __name__ == "__main__":
    main()
