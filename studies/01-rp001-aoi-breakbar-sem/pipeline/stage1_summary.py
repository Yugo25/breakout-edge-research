"""RP-001 段階1：記述統計とランダムとの比較（探索期間のみ）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/stage1_summary.py
出力:   studies/01-rp001-aoi-breakbar-sem/results/stage1_summary.out
信頼区間は、同じ日の事象をまとめて再抽出する日付ブロック・ブートストラップ（2,000回）で求める。
"""
import numpy as np
import pandas as pd
from common import BASELINE, RESULTS, SEED, TABLE

B = 2000
rng = np.random.default_rng(SEED)
lines = []


def say(s=""):
    lines.append(s)


def boot_mean(df, col, by="date"):
    """日付ブロック・ブートストラップで平均の95%信頼区間。"""
    g = df.groupby(by)[col].agg(["sum", "count"])
    s, n = g["sum"].to_numpy(), g["count"].to_numpy()
    idx = rng.integers(0, len(g), size=(B, len(g)))
    est = s[idx].sum(1) / n[idx].sum(1)
    return df[col].mean(), np.percentile(est, 2.5), np.percentile(est, 97.5)


def fmt(m, lo, hi, pct=False):
    if pct:
        return f"{m * 100:.1f}%（{lo * 100:.1f}〜{hi * 100:.1f}）"
    return f"{m:+.3f}（{lo:+.3f}〜{hi:+.3f}）"


def outcome_rows(df, label, sp="035"):
    h1 = boot_mean(df, f"hit1R_{sp}")
    d2 = df.dropna(subset=[f"hit2R_given_1R_{sp}"])
    h2 = boot_mean(d2, f"hit2R_given_1R_{sp}") if len(d2) else (np.nan,) * 3
    n1 = boot_mean(df, f"net_tp1_{sp}")
    n2 = boot_mean(df, f"net_tp2_{sp}")
    return f"| {label} | {len(df)} | {fmt(*h1, pct=True)} | {fmt(*h2, pct=True)} | {fmt(*n1)} | {fmt(*n2)} |"


def main():
    d = pd.read_csv(TABLE)
    d = d[d.split == "explore"].copy()
    base = pd.read_csv(BASELINE)

    say("# RP-001 段階1 集計（探索期間）")
    say(f"事象 {len(d)}件、ランダムな足 {len(base)}本")
    say()
    say("## 1. 変数の分布")
    say("| 変数 | 平均 | 標準偏差 | 10% | 中央値 | 90% |")
    say("|---|---|---|---|---|---|")
    for c in ["n_react", "density_atr", "n_touch", "n_overshoot", "formation", "stronger_above",
              "near_extreme_atr", "near_close_atr", "bb_body_atr", "bb_wick_ratio", "bb_penetration_atr",
              "atr_level", "risk_atr_035", "chain"]:
        x = d[c].astype(float)
        say(f"| {c} | {x.mean():.2f} | {x.std():.2f} | {x.quantile(.1):.2f} | {x.median():.2f} | {x.quantile(.9):.2f} |")
    say()
    say("## 2. 成果（スプレッド 0.35ドル）")
    say("割合・平均と、日付ブロック・ブートストラップの95%信頼区間")
    say()
    say("| 区分 | 件数 | +1R到達率 | +2R到達率（+1R到達済みの中で） | 平均Net R（TP 1R） | 平均Net R（TP 2R） |")
    say("|---|---|---|---|---|---|")
    say(outcome_rows(d, "全体"))
    for k, g in d.groupby("dir"):
        say(outcome_rows(g, f"向き：{k}"))
    for k, g in d.groupby("chain"):
        say(outcome_rows(g, f"連鎖：{'あり' if k else 'なし'}"))
    for k, g in d.groupby("session"):
        say(outcome_rows(g, f"時間帯：{k}"))
    say()
    say("## 3. スプレッドの感度分析（全体）")
    say("| スプレッド | +1R到達率 | 平均Net R（TP 1R） | 平均Net R（TP 2R） |")
    say("|---|---|---|---|")
    for sp, lab in (("025", "0.25"), ("035", "0.35"), ("050", "0.50")):
        say(f"| {lab}ドル | {fmt(*boot_mean(d, f'hit1R_{sp}'), pct=True)} | {fmt(*boot_mean(d, f'net_tp1_{sp}'))} | {fmt(*boot_mean(d, f'net_tp2_{sp}'))} |")
    say()
    say("## 4. 期限切れと決済の内訳（TP 1R、スプレッド 0.35ドル）")
    tp = (d.net_tp1_035 == 1).mean()
    sl = (d.net_tp1_035 == -1).mean()
    say(f"TP到達 {tp * 100:.1f}%、SL到達 {sl * 100:.1f}%、期限切れ {(1 - tp - sl) * 100:.1f}%")
    say()
    say("## 5. ランダムな足との比較")
    m = base.groupby("event_b")[["hit1R", "net_tp1", "net_tp2"]].mean().add_prefix("rand_")
    p = d.set_index("b").join(m, how="inner")
    p["diff_hit1R"] = p["hit1R_035"] - p["rand_hit1R"]
    p["diff_net1"] = p["net_tp1_035"] - p["rand_net_tp1"]
    p["diff_net2"] = p["net_tp2_035"] - p["rand_net_tp2"]
    say(f"比較できた事象 {len(p)}件（ランダムな足が1本以上ある事象）")
    say()
    say("| 指標 | AOIのブレイク | ランダムな足 | 差（AOI − ランダム） |")
    say("|---|---|---|---|")
    say(f"| +1R到達率 | {p.hit1R_035.mean() * 100:.1f}% | {p.rand_hit1R.mean() * 100:.1f}% | {fmt(*boot_mean(p, 'diff_hit1R'), pct=True)} |")
    say(f"| 平均Net R（TP 1R） | {p.net_tp1_035.mean():+.3f} | {p.rand_net_tp1.mean():+.3f} | {fmt(*boot_mean(p, 'diff_net1'))} |")
    say(f"| 平均Net R（TP 2R） | {p.net_tp2_035.mean():+.3f} | {p.rand_net_tp2.mean():+.3f} | {fmt(*boot_mean(p, 'diff_net2'))} |")
    rb = base.dropna(subset=["hit2R_given_1R"])
    say(f"| +2R到達率（+1R到達済みの中で） | {d.hit2R_given_1R_035.mean() * 100:.1f}% | {rb.hit2R_given_1R.mean() * 100:.1f}% | （対応なし） |")
    say()
    say("## 6. 副次的な成果の分布（スプレッド 0.35ドル）")
    say("| 変数 | 平均 | 10% | 中央値 | 90% |")
    say("|---|---|---|---|---|")
    for c in ["reach_r", "adverse_r"]:
        x = d[c]
        say(f"| {c} | {x.mean():.2f} | {x.quantile(.1):.2f} | {x.median():.2f} | {x.quantile(.9):.2f} |")
    t = d.bars_to_1r.dropna()
    say()
    say("+1Rに届くまでの本数（届いた事象）：" + "、".join(
        f"{a}〜{b}本 {((t >= a) & (t <= b)).mean() * 100:.0f}%" for a, b in ((1, 2), (3, 6), (7, 20))))
    say(f"逆行幅率が1（SLに到達＝ブレイク足の否定）の割合：{(d.adverse_r >= 1).mean() * 100:.1f}%")

    out = RESULTS / "stage1_summary.out"
    out.write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
