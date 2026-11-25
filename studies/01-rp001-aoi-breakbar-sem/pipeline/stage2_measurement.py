"""RP-001 段階2（前半）：測定モデルのためのデータ準備と、AOIの2指標の信頼性（探索期間のみ。成果は使わない）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/stage2_measurement.py
出力:   studies/01-rp001-aoi-breakbar-sem/results/stage2_reliability.out  … 記述統計、相関、Spearman–Brown 係数、計算上の相関の確認
        studies/01-rp001-aoi-breakbar-sem/results/stage2_reliability.csv  … 試行の記録に使う数値
        work/rp001/stage2_data.csv            … CFA（stage2_cfa.R）に渡すデータ

方法は studies/01-rp001-aoi-breakbar-sem/protocol.md「段階2」の「分析の詳細」に従う。
"""
import json

import numpy as np
import pandas as pd
from common import EVENTS, RESULTS, SEED, TABLE, WORK

B_BOOT = 2000        # 日付ブロック・ブートストラップの回数
B_PERM = 1000        # 反応価格の入れ替えの回数
rng = np.random.default_rng(SEED)
lines = []

# 指標：すべて「大きいほど強い」向きにそろえる（研究計画 §3.2・§3.3、features.md §3.1）
INDICATORS = {
    "n_react": ("n_react", 1, "反応回数"),
    "dens_rev": ("density_atr", -1, "反応の密集度（逆向き）"),
    "t_reject_close": ("t_reject_close", 1, "手前で確定した割合"),
    "t_dwell_rev": ("t_dwell", -1, "滞在本数（逆向き）"),
    "t_wick": ("t_wick", 1, "価格帯側のヒゲ比率"),
    "n_touch": ("n_touch", 1, "接触の本数"),
    "bb_body": ("bb_body_atr", 1, "ブレイク足：実体の大きさ"),
    "bb_wick_rev": ("bb_wick_ratio", -1, "ブレイク足：ヒゲ比率（逆向き）"),
    "bb_pen": ("bb_penetration_atr", 1, "ブレイク足：抜け幅"),
}


def say(s=""):
    lines.append(s)


def sb(r):
    return 2 * r / (1 + r)


def sb_text(r, lo=None, hi=None):
    """Spearman–Brown 係数と判定。r が負なら、2指標は同じ向きの強さを測っていないので係数は意味を持たない。"""
    if r <= 0:
        return "r が負（2指標が逆向きに動く）ため、Spearman–Brown 係数は意味を持たない … 基準に届かない"
    ci = f"（95%CI {sb(lo):.3f}〜{sb(hi):.3f}）" if lo is not None and lo > 0 else ""
    verdict = "基準を満たす" if sb(r) >= .70 else ("限界つきで採用" if sb(r) >= .60 else "基準に届かない")
    return f"Spearman–Brown = {sb(r):.3f}{ci} … {verdict}"


def boot_corr(df, x, y, method):
    """日付ブロック・ブートストラップで相関の分布を作る。"""
    groups = [g.index.to_numpy() for _, g in df.groupby("date")]
    out = np.empty(B_BOOT)
    for i in range(B_BOOT):
        pick = rng.integers(0, len(groups), len(groups))
        idx = np.concatenate([groups[j] for j in pick])
        out[i] = df.loc[idx, [x, y]].corr(method=method).iloc[0, 1]
    return out


def main():
    t = pd.read_csv(TABLE)
    t = t[t["split"] == "explore"].reset_index(drop=True)
    d = pd.DataFrame({"date": t["date"], "dir": t["dir"], "b": t["b"]})
    for k, (col, sign, _) in INDICATORS.items():
        d[k] = sign * t[col]

    say("RP-001 段階2：測定モデル（前半）— データと AOI の2指標の信頼性")
    say(f"探索期間の事象 {len(d)}件（買い {sum(d['dir'] == 'long')}・売り {sum(d['dir'] == 'short')}）、日数 {d['date'].nunique()}")
    say("指標はすべて「大きいほど強い」向きにそろえた（密集度・滞在本数・ブレイク足のヒゲ比率は符号を反転）")
    say()

    say("## 1. 指標の分布（向きをそろえた後の値）")
    say(f"{'指標':<16}{'欠測':>5}{'平均':>9}{'SD':>8}{'最小':>9}{'中央値':>9}{'最大':>9}{'歪度':>7}")
    for k, (_, _, name) in INDICATORS.items():
        x = d[k]
        say(f"{k:<16}{x.isna().sum():>5}{x.mean():>9.3f}{x.std():>8.3f}{x.min():>9.3f}{x.median():>9.3f}"
            f"{x.max():>9.3f}{x.skew():>7.2f}  {name}")
    say()
    say("反応回数の内訳: " + "、".join(f"{k}回 {v}件" for k, v in d["n_react"].value_counts().sort_index().items()))
    say()

    keys = list(INDICATORS)
    for method, label in (("pearson", "ピアソン"), ("spearman", "スピアマン")):
        say(f"## 2. 相関行列（{label}）")
        c = d[keys].corr(method=method)
        say(" " * 16 + "".join(f"{k[:8]:>9}" for k in keys))
        for a in keys:
            say(f"{a:<16}" + "".join(f"{c.loc[a, b]:>9.3f}" for b in keys))
        say()

    say("## 3. AOIの2指標の信頼性（反応回数 × 密集度（逆向き））")
    say("基準：Spearman–Brown 係数 ≥ .70（r ≥ .54）。探索的研究として .60 以上（r ≥ .43）なら限界つきで採用")
    rel = []
    for method, label, role in (("pearson", "ピアソン", "主"), ("spearman", "スピアマン", "感度分析(a)")):
        r = d[["n_react", "dens_rev"]].corr(method=method).iloc[0, 1]
        bs = boot_corr(d, "n_react", "dens_rev", method)
        lo, hi = np.percentile(bs, [2.5, 97.5])
        say(f"{role:<10} {label}: r = {r:.3f}（95%CI {lo:.3f}〜{hi:.3f}）→ {sb_text(r, lo, hi)}")
        rel.append(dict(analysis="aoi_2ind_spearman_brown", setting=f"{method}_r", role=role, n=len(d), r=r,
                        r_lo=lo, r_hi=hi, sb=sb(r) if r > 0 else None, passed=int(r > 0 and sb(r) >= .70)))
    for dr in ("long", "short"):
        s = d[d["dir"] == dr]
        r = s[["n_react", "dens_rev"]].corr().iloc[0, 1]
        say(f"感度分析(d) {dr:<5}: n = {len(s)}、r = {r:.3f} → {sb_text(r)}")
        rel.append(dict(analysis="aoi_2ind_spearman_brown", setting=f"pearson_r_{dr}", role="感度分析(d)", n=len(s),
                        r=r, sb=sb(r) if r > 0 else None, passed=int(r > 0 and sb(r) >= .70)))
    say()

    say("## 4. 計算上の相関の確認（反応価格の入れ替え）")
    ev = {e["b"]: e for e in json.loads(EVENTS.read_text())["events"]}
    offsets, ns = [], []
    for b in d["b"]:
        e = ev[b]
        p = np.array([r["price"] for r in e["reactions"]])
        offsets.append((p - p.mean()) / e["atr"])
        ns.append(len(p))
    pool, ns = np.concatenate(offsets), np.array(ns)
    check = np.array([np.std(o) for o in offsets])
    assert np.allclose(-check, d["dens_rev"].to_numpy()), "密集度の再計算がテーブルと一致しない"
    starts = np.concatenate([[0], np.cumsum(ns)[:-1]])
    null = np.empty(B_PERM)
    for i in range(B_PERM):
        x = rng.permutation(pool)                  # 全反応の価格を入れ替え、元の反応回数で事象に配り直す
        m = np.add.reduceat(x, starts) / ns
        dens = np.sqrt(np.add.reduceat(x * x, starts) / ns - m * m)
        null[i] = np.corrcoef(ns, -dens)[0, 1]
    r_obs = d[["n_react", "dens_rev"]].corr().iloc[0, 1]
    say("各事象の反応回数はそのままに、反応の価格（AOIの中心からの距離 ÷ ATR）を全事象の間で入れ替えて")
    say(f"密集度を計算し直した（{B_PERM}回）。入れ替え後の相関は、反応回数と標本標準偏差の計算上の関係だけによる。")
    say(f"入れ替え後の r：平均 {null.mean():.3f}（95%範囲 {np.percentile(null, 2.5):.3f}〜{np.percentile(null, 97.5):.3f}）")
    say(f"実際の r：{r_obs:.3f}。差（計算上の関係を除いた相関の目安）：{r_obs - null.mean():.3f}")
    rel.append(dict(analysis="aoi_2ind_mechanical_corr", setting="permute_reaction_offsets", role="確認", n=len(d),
                    r=null.mean(), r_lo=np.percentile(null, 2.5), r_hi=np.percentile(null, 97.5)))
    say()

    say("## 5. 探索的な確認：負の相関の内訳（事前に決めた分析ではない。判定には使わない）")
    core_dens, n_core = [], []
    for b in d["b"]:
        e = ev[b]
        core = np.array([r["price"] for r in e["reactions"] if e["zone_bot"] <= r["price"] <= e["zone_top"]])
        core_dens.append(np.std(core) / e["atr"])
        n_core.append(len(core))
    d["n_overshoot"] = t["n_overshoot"]
    d["dens_core_rev"] = -np.array(core_dens)
    d["n_core"] = n_core
    r_ov = d[["n_react", "n_overshoot"]].corr().iloc[0, 1]
    say(f"ヒゲの反応（価格帯の外の反応）がある事象：{(d['n_overshoot'] > 0).sum()}件（{(d['n_overshoot'] > 0).mean():.1%}）。"
        f"反応回数とヒゲの反応の数の相関 r = {r_ov:.3f}")
    r_c = d[["n_react", "dens_core_rev"]].corr().iloc[0, 1]
    r_cc = d[["n_core", "dens_core_rev"]].corr().iloc[0, 1]
    say(f"価格帯の内側の反応だけで密集度を計算すると：反応回数との r = {r_c:.3f}、内側の反応の数との r = {r_cc:.3f}")
    for k, v in d[d["n_overshoot"] == 0].pipe(lambda x: [("ヒゲの反応がない事象", x)]):
        r0 = v[["n_react", "dens_rev"]].corr().iloc[0, 1]
        say(f"{k}（{len(v)}件）だけで：反応回数 × 密集度（逆向き）の r = {r0:.3f}")
        rel.append(dict(analysis="aoi_2ind_diagnostic", setting="no_overshoot_events", role="探索的", n=len(v), r=r0))
    rel.append(dict(analysis="aoi_2ind_diagnostic", setting="core_only_density", role="探索的", n=len(d), r=r_c))
    say()

    (RESULTS / "stage2_reliability.out").write_text("\n".join(lines) + "\n")
    pd.DataFrame(rel).to_csv(RESULTS / "stage2_reliability.csv", index=False, float_format="%.4f")
    d.to_csv(WORK / "stage2_data.csv", index=False)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
