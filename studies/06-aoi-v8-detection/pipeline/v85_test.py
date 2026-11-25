"""第8.5版の候補の3つの見方（先の余地・形の型・反発の質）は、確定ブレイクのあとの成果と関係するか（探索期間のみ）。

第8.4版の確定ブレイク（XAUUSD・EURUSD）に v85.py の属性を付け、
  1. 本人の強さの評価 第1回（32件）と比べる（見方が本人の目を写しているか）
  2. 終値から ±1ATR の枠（スプレッドなし）と RR 1:1 の Net R（コスト込み）と比べる
使い方: python3 studies/06-aoi-v8-detection/pipeline/v85_test.py   （diagnose_v84.py を2銘柄で実行した後）
出力:   studies/06-aoi-v8-detection/results/v85_test/summary.out、events.csv.gz
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.argv = sys.argv[:1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import level_test as LT  # noqa: E402
import tip_aoi as T  # noqa: E402
import v84  # noqa: E402
import v85  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402

ROOT = LT.ROOT
OUT = ROOT / "studies/06-aoi-v8-detection/results/v85_test"
OUT.mkdir(parents=True, exist_ok=True)
SETS = (("XAUUSD", "v84_diag_events.csv", "net1_s0.35"), ("EURUSD", "v84_diag_events_eurusd.csv", "net1_s8e-05"))
NUM = ["room_any", "room_strong", "gap_frac", "gap_dep", "early_span", "late_reb", "reb_depth", "hug"]
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def attrs(sym):
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{sym}.json")
    atr = atr_series(bars, 14)
    side = {1: bars, -1: T.mirror(bars)}
    det = {d: v84.Long84(bs, atr, v84.PARAMS_V84) for d, bs in side.items()}
    ev = json.loads((ROOT / f"work/aoi_v8/v84_events_{sym.lower()}.json").read_text())
    rows = []
    for e in ev:
        d = 1 if e["dir"] == "long" else -1
        b, A, L = e["b"], e["atr"], d * e["L"]
        st = det[d].line_state(b, L, A, set())
        r = dict(sym=sym, b=b, d=d)
        r.update(v85.room(side[d], b, A))
        r.update(v85.form(side[d], b, L, A, st["rebounds"], e["first"]))
        rows.append(r)
    return pd.DataFrame(rows)


def main():
    rng = np.random.default_rng(LT.SEED)
    F = pd.concat([pd.read_csv(ROOT / "work/aoi_v8" / f)[["b", "date", "year", "br_1_1", "points", "rebounds", "formation", "pokes", c]]
                   .rename(columns={c: "net"}).assign(sym=s).merge(attrs(s), on=["sym", "b"]) for s, f, c in SETS], ignore_index=True)
    F.to_csv(OUT / "events.csv.gz", index=False, float_format="%.6g")
    say("# 第8.5版の候補の3つの見方と、確定ブレイクのあとの成果（第8.4版の事象、探索期間のみ）")
    say(f"事象 {len(F):,}件（" + "・".join(f"{s} {int((F.sym == s).sum()):,}" for s, _, _ in SETS) + "）。枠＝終値から ±1ATR（スプレッドなし）。"
        "Net R＝RR 1:1、コスト込み。区間は日単位のブートストラップ 95%。")

    say("\n## 1. 本人の強さの評価 第1回（32件）との対応")
    A = pd.read_csv(ROOT / "studies/06-aoi-v8-detection/results/v85_review/round1_answers.csv").fillna("")
    A = A.merge(pd.read_csv(ROOT / "studies/06-aoi-v8-detection/results/v85_review/round1_key.csv")[["id", "sym", "b"]], on="id").merge(F, on=["sym", "b"])
    A["score"] = A.verdict.map({"ok": 2, "maybe": 1, "ng": 0})
    for f in NUM:
        r, p = stats.spearmanr(A[f], A.score)
        say(f"- {f}: ρ {r:+.2f}（p {p:.3f}）  強い {A[A.score == 2][f].median():.2f}・中くらい {A[A.score == 1][f].median():.2f}・弱い {A[A.score == 0][f].median():.2f}（中央値）")
    say("- 形の型 × 評価: " + "  ".join(f"{k} 強い {int((g.score == 2).sum())}・中くらい {int((g.score == 1).sum())}・弱い {int((g.score == 0).sum())}" for k, g in A.groupby("form")))
    for nm, ids in (("「離れて戻った」とメモした4件（q07・q10・q28・q32）", ["s1-q07", "s1-q10", "s1-q28", "s1-q32"]),
                    ("「先に水準が控えている」とメモした3件（q14・q22・q23）", ["s1-q14", "s1-q22", "s1-q23"]),
                    ("「反発が浅い・張りついている」のタグ4件（q06・q08・q12・q31）", ["s1-q06", "s1-q08", "s1-q12", "s1-q31"])):
        x = A[A.id.isin(ids)]
        say(f"- {nm}: " + "  ".join(f"{r.id[3:]} {r.form}/空白 {r.gap_frac:.2f}・離れ {r.gap_dep:.1f}/余地 {r.room_any:.1f}（集まり {r.room_strong:.1f}）/反発の深さ {r.reb_depth:.1f}・張りつき {r.hug:.2f}"
                                    for r in x.itertuples()))
    say(f"- 32件の中央値: 余地 {A.room_any.median():.1f}（集まり {A.room_strong.median():.1f}）、反発の深さ {A.reb_depth.median():.1f}、張りつき {A.hug.median():.2f}。"
        f"全事象で離れて戻った型は {(F.form == 'away').mean():.0%}")

    say("\n## 2. 成果との関係（全事象）")
    say("### 順位相関（枠）")
    for f in NUM:
        say(f"- {f}: " + "  ".join(f"{s} ρ {stats.spearmanr(g[f], g.br_1_1)[0]:+.3f}（p {stats.spearmanr(g[f], g.br_1_1)[1]:.2f}）" for s, g in F.groupby("sym", sort=False)))
    say("### 区分ごと")

    def row(nm, x):
        lo, hi = LT.boot_ci(x.br_1_1, x.date, rng)
        l2, h2 = LT.boot_ci(x.net, x.date, rng)
        say(f"- {nm}: {len(x):,}件  枠 {x.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  Net R {x.net.mean():+.3f}（{l2:+.3f}〜{h2:+.3f}）  "
            + "・".join(f"{s} {x[x.sym == s].br_1_1.mean():+.3f}" for s, _, _ in SETS))

    row("全体", F)
    row("箱の型", F[F.form == "box"])
    row("離れて戻った型", F[F.form == "away"])
    aw = F[F.form == "away"]
    row("離れて戻った型・空白の前に12本以上反発していた", aw[aw.early_span >= 12])
    row("離れて戻った型・空白の前の反発が12本未満", aw[aw.early_span < 12])
    row("離れて戻った型・戻ってからの反発が0〜1回", aw[aw.late_reb <= 1])
    for a, b_ in ((0, 1), (1, 2), (2, 4), (4, 99)):
        row(f"先の余地（どの水準でも）{a}〜{b_ if b_ < 99 else ''}ATR", F[(F.room_any >= a) & (F.room_any < b_)])
    for a, b_ in ((0, 1.5), (1.5, 3), (3, 99)):
        row(f"先の余地（集まった水準）{a}〜{b_ if b_ < 99 else ''}ATR", F[(F.room_strong >= a) & (F.room_strong < b_)])
    for f, nm in (("reb_depth", "反発の深さ"), ("hug", "張りつき")):
        q = F.groupby("sym")[f].transform(lambda v: pd.qcut(v.rank(method="first"), 3, labels=False))
        for k, lab in enumerate(("下位", "中位", "上位")):
            row(f"{nm} {lab}3分の1", F[q == k])
    row("箱の型 × 余地（どの水準でも）2ATR 以上 × 反発の深さ 上位3分の2", F[(F.form == "box") & (F.room_any >= 2)
        & (F.groupby("sym").reb_depth.transform(lambda v: v.rank(pct=True)) > 1 / 3)])

    say("\n## 3. RR 1:1・1:1.5 に届くか（終値で入り、SL はブレイク足の外、24本以内。届かなければ24本目の終値で決済）")
    say("勝率＝TP に先に届いた割合。Net R はコスト込み（かっこ内は区間）と、スプレッドなし。損益が0になる勝率は 1:1 で 50%、1:1.5 で 40%。")
    R = pd.concat([pd.read_csv(ROOT / "work/aoi_v8" / f)[["b", f"hit1_s{sp}", f"hit1.5_s{sp}", f"net1.5_s{sp}", "net1_s0", "net1.5_s0"]]
                   .rename(columns={f"hit1_s{sp}": "hit1", f"hit1.5_s{sp}": "hit15", f"net1.5_s{sp}": "net15", "net1_s0": "net1_0", "net1.5_s0": "net15_0"})
                   .assign(sym=s) for (s, f, _), sp in zip(SETS, ("0.35", "8e-05"))], ignore_index=True)
    G = F.merge(R, on=["sym", "b"])
    dq = G.groupby("sym").reb_depth.transform(lambda v: v.rank(pct=True))

    def rr(nm, x):
        l1, h1 = LT.boot_ci(x.net, x.date, rng)
        l2, h2 = LT.boot_ci(x.net15, x.date, rng)
        say(f"- {nm}: {len(x):,}件  1:1 勝率 {x.hit1.mean():.1%}・Net R {x.net.mean():+.3f}（{l1:+.3f}〜{h1:+.3f}）・スプレッドなし {x.net1_0.mean():+.3f}  ｜"
            f"1:1.5 勝率 {x.hit15.mean():.1%}・Net R {x.net15.mean():+.3f}（{l2:+.3f}〜{h2:+.3f}）・スプレッドなし {x.net15_0.mean():+.3f}")

    rr("全体", G)
    for s_, _, _ in SETS:
        rr(s_, G[G.sym == s_])
    rr("箱の型", G[G.form == "box"])
    rr("離れて戻った型", G[G.form == "away"])
    rr("離れて戻った型・空白の前に12本以上反発", G[(G.form == "away") & (G.early_span >= 12)])
    rr("離れて戻った型・戻ってからの反発が0〜1回", G[(G.form == "away") & (G.late_reb <= 1)])
    rr("先の水準まで 1ATR 未満", G[G.room_any < 1])
    rr("先の水準まで 1〜4ATR", G[(G.room_any >= 1) & (G.room_any < 4)])
    rr("先の水準まで 4ATR 以上", G[G.room_any >= 4])
    rr("集まった水準まで 1.5ATR 未満", G[G.room_strong < 1.5])
    rr("集まった水準まで 3ATR 以上", G[G.room_strong >= 3])
    rr("反発の深さ 下位3分の1", G[dq <= 1 / 3])
    rr("反発の深さ 上位3分の1", G[dq > 2 / 3])
    rr("箱の型 × 先の水準 2ATR 以上 × 反発の深さ 上位3分の2", G[(G.form == "box") & (G.room_any >= 2) & (dq > 1 / 3)])
    (OUT / "summary.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
