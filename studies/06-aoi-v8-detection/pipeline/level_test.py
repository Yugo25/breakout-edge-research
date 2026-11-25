"""AOI の線そのものに情報があるか：線に届いた時点から見る（探索的な記述、探索期間のみ）。

これまでの検証は、ブレイクが終値で確定した足から先だけを見た。ここでは一段戻って、第8.4版の規則で有効な線
（独立した点が2つ以上、形成 12〜50本）に、値動きが改めて届いた足から見る。問いは3つ。
  1. 線は止めるのか：線に届いたあと、線から −1ATR と +1ATR のどちらに先に届くか（線から測る）
  2. 待つことの代償：終値でのブレイク確定を待たず、線に届いた時点（逆指値）で入ったらどうなるか
  3. 反応を取る：線に届いて終値が線の手前に戻った足（反応）のあと、線から離れる向きに進むか
比較の相手は、同じ手順で測った
  C1 ただの高値：直近24本の最高値（安値）で、有効な線が近くにないもの（1回だけ反発した価格）
  C2 任意の価格：直近12本の実体の高値から、AOI の線と同じ分布の距離だけ上に置いた、反応の履歴のない価格
買い（上の線）で書き、売りは上下を反転して同じ処理を通す。

届いた足の扱い：前の足は線に届いておらず（高値 < 線 − eps×ATR）、その足の始値は線より下。その足の高値が線 + 1ATR に
届けば +1。その足の安値は、線に届く前か後か分からないので数えない（比較の相手も同じ扱い）。次の足からは、同じ足で
両方に触れたら −1。24本で決着しなければ、24本目の終値の位置（ATR 単位）。

使い方: python3 studies/06-aoi-v8-detection/pipeline/level_test.py [XAUUSD|EURUSD]
出力:   studies/06-aoi-v8-detection/results/level_test{,_eurusd}/summary.out、tests.csv
図:     python3 studies/06-aoi-v8-detection/pipeline/level_test_plot.py → studies/06-aoi-v8-detection/results/level_test/line_vs_close.png
"""
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tip_aoi as T  # noqa: E402
import v84  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.splits import split_of  # noqa: E402

SYM = sys.argv[1].upper() if len(sys.argv) > 1 else "XAUUSD"
SPREAD = {"XAUUSD": 0.35, "EURUSD": 0.00008}[SYM]      # 往復のコストの目安（diagnose_v84.py の主なスプレッドと同じ）
TAG = "" if SYM == "XAUUSD" else "_" + SYM.lower()
OUT = ROOT / f"studies/06-aoi-v8-detection/results/level_test{TAG}"
OUT.mkdir(parents=True, exist_ok=True)
HORIZON = 24
SEED = 20261110
B = 2000
P = v84.PARAMS_V84
C1_LOOK = 24

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def boot_ci(x, groups, rng, b=B):
    x = np.asarray(x, float)
    codes = pd.factorize(np.asarray(groups))[0]
    sums = np.bincount(codes, weights=x)
    cnts = np.bincount(codes)
    pick = rng.integers(0, len(sums), (b, len(sums)))
    return np.percentile(sums[pick].sum(1) / cnts[pick].sum(1), [2.5, 97.5])


def boot_diff(x, gx, y, gy, rng, b=B):
    def draws(v, g):
        codes = pd.factorize(np.asarray(g))[0]
        sums = np.bincount(codes, weights=np.asarray(v, float))
        cnts = np.bincount(codes)
        pick = rng.integers(0, len(sums), (b, len(sums)))
        return sums[pick].sum(1) / cnts[pick].sum(1)
    return np.percentile(draws(x, gx) - draws(y, gy), [2.5, 97.5])


def outcome(H, Lo, C, b, L, A):
    """線 L に届いた足 b からの成果（線から測る、ATR 単位）。"""
    end = min(len(H), b + 1 + HORIZON)
    r = dict(close_pos=(C[b] - L) / A, brk=float(C[b] > L + P["brk"] * A), reject=float(C[b] < L))
    res = None
    if H[b] >= L + A:
        res = 1.0
    else:
        for q in range(b + 1, end):
            if Lo[q] <= L - A:
                res = -1.0
                break
            if H[q] >= L + A:
                res = 1.0
                break
    r["br"] = (C[end - 1] - L) / A if res is None else res
    r["up_first"] = np.nan if res is None else float(res > 0)
    # 保守的な版：届いた足の安値が線 − 1ATR 以下なら、順序にかかわらず −1（下限の目安）
    r["br_cons"] = -1.0 if Lo[b] <= L - A else r["br"]
    r["amb"] = float(Lo[b] <= L - A)
    # 届いた足の終値から、線から離れる向き（下）に測った ±1ATR。上に先に届いたら −1（同じ足で両方なら −1）
    res = None
    for q in range(b + 1, end):
        if H[q] >= C[b] + A:
            res = -1.0
            break
        if Lo[q] <= C[b] - A:
            res = 1.0
            break
    r["fade"] = (C[b] - C[end - 1]) / A if res is None else res
    # 届いた足の終値から、線を抜ける向き（上）に測った ±1ATR
    res = None
    for q in range(b + 1, end):
        if Lo[q] <= C[b] - A:
            res = -1.0
            break
        if H[q] >= C[b] + A:
            res = 1.0
            break
    r["go"] = (C[end - 1] - C[b]) / A if res is None else res
    return r


def run_side(bars, d, split, rnd, gaps_pool):
    """買いの向きにそろえた bars で、線に届いた足を集める。gaps_pool が None なら AOI と C1 だけ（1回目）。"""
    atr = atr_series(bars, 14)
    det = v84.Long84(bars, atr, P)
    H = np.array([x["h"] for x in bars])
    Lo = np.array([x["l"] for x in bars])
    C = np.array([x["c"] for x in bars])
    O = np.array([x["o"] for x in bars])
    BH = np.maximum(O, C)
    rows = []
    k = P["reset_k"]
    for b in range(max(P["form_max"] + 1, 200), len(bars) - HORIZON):
        A = atr[b - 1]
        if not A or split[b] != "explore":
            continue
        M = BH[b - P["form_min"]:b].max()
        if H[b] < M - (k + 2 * P["tip"]) * A:
            continue
        base = dict(b=b, d=d, t=bars[b]["t"], atr=A)
        fresh = lambda L: O[b] < L <= H[b] and H[b - 1] < L - P["eps"] * A  # noqa: E731
        aoi_L = None
        if gaps_pool is None:
            lo_L = M - (k + 2 * P["tip"]) * A
            hi_L = min(H[b], M + P["cand_hi"] * A)
            cands = sorted({v for q in range(b - P["form_max"], b) for v in (bars[q]["h"], T.body_hi(bars[q]))
                            if lo_L <= v <= hi_L})
            states = [s for s in (det.line_state(b, L, A, set()) for L in cands) if s]
            states = [s for s in states if P["form_min"] <= b - s["first"] <= P["form_max"]]
            good = []
            for s in states:
                pts, ok, _ = det.points(s, b, A)
                if ok:
                    s["npts"] = len(pts)
                    good.append(s)
            kept = []
            for s in sorted(good, key=lambda s: s["key"], reverse=True):
                if all(abs(s["L"] - k2["L"]) > 2 * P["tip"] * A for k2 in kept):
                    kept.append(s)
            hit = sorted((s for s in kept if fresh(s["L"])), key=lambda s: s["L"])
            if hit:
                s = hit[0]
                aoi_L = s["L"]
                last = s["reacts"][-1]
                rows.append(dict(base, grp="AOI", L=s["L"], gap_m=(s["L"] - M) / A, rebounds=len(s["rebounds"]),
                                 points=s["npts"], formation=b - s["first"], pokes=len(s["pokes"]), since_last=b - last,
                                 dep_last=max(0.0, (s["L"] - Lo[last:b].min()) / A),
                                 amp=(s["L"] - Lo[s["first"]:b].min()) / A, **outcome(H, Lo, C, b, s["L"], A)))
            near = [s["L"] for s in kept]
            L1 = H[b - C1_LOOK:b].max()                         # C1：ただの高値
            if fresh(L1) and all(abs(L1 - x) > 2 * P["tip"] * A for x in near):
                q1 = b - C1_LOOK + int(np.argmax(H[b - C1_LOOK:b]))
                rows.append(dict(base, grp="C1 ただの高値", L=L1, gap_m=(L1 - M) / A, since_last=b - q1,
                                 dep_last=max(0.0, (L1 - Lo[q1:b].min()) / A), **outcome(H, Lo, C, b, L1, A)))
            rows.append(dict(base, grp="_near", L=np.nan, near=near))
        else:
            L2 = M + rnd.choice(gaps_pool) * A                  # C2：任意の価格
            if fresh(L2) and H[b - P["form_min"]:b].max() < L2 - P["eps"] * A:   # 直近12本に、この価格へ届いた足がない
                rows.append(dict(base, grp="C2 任意の価格", L=L2, gap_m=(L2 - M) / A, **outcome(H, Lo, C, b, L2, A)))
    return rows


def main():
    rng = np.random.default_rng(SEED)
    rnd = random.Random(SEED)
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{SYM}.json")
    split = [split_of(bars, i, HORIZON) for i in range(len(bars))]
    rows = []
    for d, bs in ((1, bars), (-1, T.mirror(bars))):
        r1 = run_side(bs, d, split, rnd, None)
        near = {r["b"]: r["near"] for r in r1 if r["grp"] == "_near"}
        r1 = [r for r in r1 if r["grp"] != "_near"]
        gaps = [r["gap_m"] for r in r1 if r["grp"] == "AOI"]
        r2 = [r for r in run_side(bs, d, split, rnd, gaps)
              if all(abs(r["L"] - x) > 2 * P["tip"] * r["atr"] for x in near.get(r["b"], []))]
        rows += r1 + r2
    D = pd.DataFrame(rows).drop(columns=["near"], errors="ignore")
    D["date"] = pd.to_datetime(D["t"], unit="s", utc=True).dt.strftime("%Y-%m-%d")
    D["year"] = pd.to_datetime(D["t"], unit="s", utc=True).dt.year
    D.to_csv(OUT / "tests.csv", index=False, float_format="%.6g")

    say(f"# AOI の線に届いた時点からの検証（{SYM} 1h、Dukascopy bid、探索期間のみ、第8.4版の規則）")
    say("成果は線から測った ATR 単位、スプレッドなし。br＝線から +1ATR と −1ATR のどちらに先に届くか（+1 / −1 / 期限切れは終値の位置）。")
    G = {g: x for g, x in D.groupby("grp")}
    A_, C1, C2 = G["AOI"], G["C1 ただの高値"], G["C2 任意の価格"]

    say()
    say("## 1. 線は止めるのか（線に届いた足から）")
    for g, x in G.items():
        lo, hi = boot_ci(x["br"], x["date"], rng)
        say(f"- {g}: {len(x):,}件（買い {int((x.d == 1).sum())}・売り {int((x.d == -1).sum())}）  +1ATR が先 {x.up_first.mean():.1%}  "
            f"br {x.br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  その足の終値がブレイク（線 + 0.32ATR 超）{x.brk.mean():.1%}  "
            f"終値が線の手前 {x.reject.mean():.1%}  終値の位置 {x.close_pos.mean():+.3f}")
    for nm, c in (("C1 ただの高値", C1), ("C2 任意の価格", C2)):
        lo, hi = boot_diff(A_["br"], A_["date"], c["br"], c["date"], rng)
        say(f"- AOI − {nm}: br {A_.br.mean() - c.br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  "
            f"終値が線の手前に戻る割合の差 {A_.reject.mean() - c.reject.mean():+.1%}")
    say("### 順序の仮定によらない確かめ")
    say("届いた足の終値の位置（終値 − 線、ATR）は、足の中の順序を仮定しない。線に届いた時点で偏りがなければ、平均は0になる。")
    for g, x in G.items():
        lo, hi = boot_ci(x["close_pos"], x["date"], rng)
        lo2, hi2 = boot_ci(x["br_cons"], x["date"], rng)
        say(f"- {g}: 終値の位置 {x.close_pos.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  保守的な br {x.br_cons.mean():+.3f}（{lo2:+.3f}〜{hi2:+.3f}）  "
            f"届いた足の安値が線 − 1ATR 以下 {x.amb.mean():.1%}")
    for nm, c in (("C1 ただの高値", C1), ("C2 任意の価格", C2)):
        lo, hi = boot_diff(A_["close_pos"], A_["date"], c["close_pos"], c["date"], rng)
        lo2, hi2 = boot_diff(A_["br_cons"], A_["date"], c["br_cons"], c["date"], rng)
        say(f"- AOI − {nm}: 終値の位置 {A_.close_pos.mean() - c.close_pos.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  "
            f"保守的な br {A_.br_cons.mean() - c.br_cons.mean():+.3f}（{lo2:+.3f}〜{hi2:+.3f}）")
    say(f"### コストを引いた目安（1回の往復でスプレッド {SPREAD:g} を払うとして、br − スプレッド ÷ ATR）")
    for g, x in G.items():
        net = x["br"] - SPREAD / x["atr"]
        netc = x["br_cons"] - SPREAD / x["atr"]
        lo, hi = boot_ci(net, x["date"], rng)
        say(f"- {g}: {net.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  保守的な版 {netc.mean():+.3f}  スプレッド ÷ ATR の平均 {(SPREAD / x['atr']).mean():.3f}")
    net = A_["br"] - SPREAD / A_["atr"]
    say("- AOI 年ごと（コスト込み）: " + "  ".join(f"{y} {net[A_.year == y].mean():+.2f}" for y in sorted(A_.year.unique())))
    say("### 向き・年ごと（AOI の br、かっこ内は C2）")
    say("- 向き: " + "  ".join(f"{'買い' if d == 1 else '売り'} {x.br.mean():+.3f}（{C2[C2.d == d].br.mean():+.3f}）" for d, x in A_.groupby("d")))
    say("- 年: " + "  ".join(f"{y} {x.br.mean():+.2f}（{C2[C2.year == y].br.mean():+.2f}）" for y, x in A_.groupby("year")))
    say("### AOI の強さごと（br）")
    for f, bins in (("points", [(2, 2), (3, 3), (4, 99)]), ("rebounds", [(2, 2), (3, 3), (4, 4), (5, 99)]),
                    ("formation", [(12, 18), (19, 30), (31, 50)]), ("since_last", [(2, 3), (4, 8), (9, 99)])):
        s_ = []
        for a, b_ in bins:
            x = A_[(A_[f] >= a) & (A_[f] <= b_)]
            if len(x) >= 30:
                lo, hi = boot_ci(x["br"], x["date"], rng, b=500)
                s_.append(f"{a}〜{b_ if b_ < 99 else ''}: {x.br.mean():+.3f}（{lo:+.2f}〜{hi:+.2f}、{len(x)}件、手前に戻る {x.reject.mean():.0%}）")
        say(f"- {f}: " + "  ".join(s_))

    say()
    say("## 2. 待つことの代償（線に届いた足を、終値の位置で分ける。go＝その足の終値から抜ける向きの ±1ATR）")
    for g, x in (("AOI", A_), ("C1 ただの高値", C1), ("C2 任意の価格", C2)):
        say(f"### {g}")
        for nm, q in (("終値がブレイク（線 + 0.32ATR 超）", x.brk == 1), ("終値が線〜線 + 0.32ATR", (x.brk == 0) & (x.reject == 0)),
                      ("終値が線の手前（反応）", x.reject == 1)):
            y = x[q]
            lo, hi = boot_ci(y["go"], y["date"], rng, b=1000)
            lo2, hi2 = boot_ci(y["br"], y["date"], rng, b=1000)
            say(f"- {nm}: {len(y):,}件（{len(y) / len(x):.0%}） 終値の位置 {y.close_pos.mean():+.2f}  "
                f"線から br {y.br.mean():+.3f}（{lo2:+.3f}〜{hi2:+.3f}）  終値から go {y.go.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    y = A_[A_.brk == 1]
    say(f"- AOI：終値でブレイクした足は、線に届いた足の {len(y) / len(A_):.0%}。その足の終値は線から平均 {y.close_pos.mean():.2f}ATR 先。"
        f"線で入っていれば、その分が含み益になっている。届いた足すべてに線で入った場合の br は上の §1")

    say()
    say("## 3. 反応を取る（終値が線の手前に戻った足の終値から、線から離れる向きの ±1ATR＝fade）")
    for g, x in (("AOI", A_), ("C1 ただの高値", C1), ("C2 任意の価格", C2)):
        y = x[x.reject == 1]
        lo, hi = boot_ci(y["fade"], y["date"], rng)
        say(f"- {g}: {len(y):,}件 fade {y.fade.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  "
            f"買い側の線 {y[y.d == 1].fade.mean():+.3f}・売り側の線 {y[y.d == -1].fade.mean():+.3f}")
    ya, yc = A_[A_.reject == 1], C2[C2.reject == 1]
    lo, hi = boot_diff(ya["fade"], ya["date"], yc["fade"], yc["date"], rng)
    say(f"- AOI − C2: {ya.fade.mean() - yc.fade.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    say("### 反応の足の形ごと（AOI。線を越えたヒゲ＝高値 − 線、終値の位置）")
    ya = ya.copy()
    for f, bins in (("close_pos", [(-9, -1.0), (-1.0, -0.5), (-0.5, -0.2), (-0.2, 0)]), ("points", [(2, 2.5), (2.5, 3.5), (3.5, 99)])):
        s_ = []
        for a, b_ in bins:
            x = ya[(ya[f] > a) & (ya[f] <= b_)] if f == "close_pos" else ya[(ya[f] >= a) & (ya[f] < b_)]
            if len(x) >= 30:
                lo, hi = boot_ci(x["fade"], x["date"], rng, b=500)
                s_.append(f"{a:g}〜{b_:g}: {x.fade.mean():+.3f}（{lo:+.2f}〜{hi:+.2f}、{len(x)}件）")
        say(f"- {f}: " + "  ".join(s_))
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
