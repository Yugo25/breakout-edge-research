"""2つの版の探索期間の取引を比べる（同じ期間・同じデータ・同じ集計の仕方）。

使い方: python3 studies/09-eq-break-method/pipeline/compare_versions.py --a studies/09-eq-break-method/results/trials/v15 --b studies/09-eq-break-method/results --name v15_v16
  --a・--b は trades_1m.csv（XAUUSD・EURUSD）・trades_1m_JPNIDXJPY.csv・trades_5m.csv を持つフォルダ。
出力: studies/09-eq-break-method/results/compare_<name>.md

比べるもの：
  - 全体：取引数・TP/SL/BE/期限・勝率・平均 Net R（日単位ブートストラップ 95% 区間）・合計 R・PF・最大ドローダウン（R）
  - 差：同じ日を引き直す日単位ブートストラップで、平均 Net R の差（B − A）の 95% 区間
  - 分解：同じブレイク（銘柄・確定時刻・向き）で、両方で取引／片方だけ取引／見送りの理由が変わった、に分けた件数と平均
  - 銘柄・向き・期間ごと、見送りの理由ごと
探索期間の取引だけを扱う（run.py が探索期間だけを書き出す）。
"""
import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
SEED = 20261117
NB = 2000


def load(path):
    with open(path) as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["net"] = float(r["net"]) if r["net"] != "" else None
        r["key"] = (r["sym"], r["t0"], r["dir"])
        r["day"] = r["t0"][:10]
    return rows


def trades(rows):
    return [r for r in rows if not r["skip"]]


def day_sums(rows):
    s, c = defaultdict(float), Counter()
    for r in rows:
        s[r["day"]] += r["net"]
        c[r["day"]] += 1
    return s, c


def boot_mean(rows, rng):
    s, c = day_sums(rows)
    u = sorted(s)
    if not u:
        return np.nan, np.nan
    S = np.array([s[d] for d in u])
    C = np.array([c[d] for d in u])
    pick = rng.integers(0, len(u), (NB, len(u)))
    m = S[pick].sum(1) / C[pick].sum(1)
    return tuple(np.percentile(m, [2.5, 97.5]))


def boot_diff(ra, rb, rng):
    """同じ日を引き直して、平均 Net R の差（B − A）の区間を出す。どちらかに取引のある日を単位にする。"""
    sa, ca = day_sums(ra)
    sb, cb = day_sums(rb)
    u = sorted(set(sa) | set(sb))
    SA = np.array([sa.get(d, 0.0) for d in u])
    CA = np.array([ca.get(d, 0) for d in u])
    SB = np.array([sb.get(d, 0.0) for d in u])
    CB = np.array([cb.get(d, 0) for d in u])
    pick = rng.integers(0, len(u), (NB, len(u)))
    d = SB[pick].sum(1) / CB[pick].sum(1) - SA[pick].sum(1) / CA[pick].sum(1)
    return float(SB.sum() / CB.sum() - SA.sum() / CA.sum()), tuple(np.percentile(d, [2.5, 97.5])), float((d <= 0).mean())


def stats(rows, rng):
    t = trades(rows)
    if not t:
        return dict(n=0)
    x = np.array([r["net"] for r in sorted(t, key=lambda r: r["t0"])])
    res = Counter(r["res"] for r in t)
    cum = np.cumsum(x)
    dd = float((np.maximum.accumulate(np.concatenate([[0], cum]))[1:] - cum).max())
    gain, loss = x[x > 0].sum(), -x[x < 0].sum()
    lo, hi = boot_mean(t, rng)
    return dict(n=len(t), tp=res["TP"], sl=res["SL"], be=res["BE"], ex=res["期限"], win=float((x > 0).mean()),
                mean=float(x.mean()), lo=lo, hi=hi, total=float(x.sum()), pf=float(gain / loss) if loss else np.inf, dd=dd)


def fmt(s):
    if s["n"] == 0:
        return "| 0 | | | | | | |"
    return (f"| {s['n']} | {s['tp']}/{s['sl']}/{s['be']}/{s['ex']} | {s['win']:.0%} | {s['mean']:+.3f}R（{s['lo']:+.3f}〜{s['hi']:+.3f}） "
            f"| {s['total']:+.1f}R | {s['pf']:.2f} | {s['dd']:.1f}R |")


def period(t0):
    y, m = int(t0[:4]), int(t0[5:7])
    if y < 2023:
        return "2015〜2022"
    if y == 2025:
        return "2025 前半" if m <= 6 else "2025 後半"
    return "2026-01〜04" if m <= 4 else "2026-09〜11"


def compare(A, B, la, lb, rng, out, title):
    out += [f"## {title}", ""]
    hdr = "| 版 | 取引 | TP/SL/BE/期限 | 勝率（Net R > 0） | 平均 Net R（95% 区間） | 合計 | PF | 最大DD |"
    out += [hdr, "|---|---|---|---|---|---|---|---|"]
    out += [f"| {la} " + fmt(stats(A, rng)), f"| {lb} " + fmt(stats(B, rng))]
    diff, (dlo, dhi), p_le0 = boot_diff(trades(A), trades(B), rng)
    out += ["", f"平均 Net R の差（{lb} − {la}）：{diff:+.3f}R（同じ日を引き直す日単位ブートストラップ 95% 区間 {dlo:+.3f}〜{dhi:+.3f}。"
            f"差が 0 以下になった割合 {p_le0:.0%}）。1h の確定ブレイク：{la} {len(A)}件、{lb} {len(B)}件。", ""]

    # 分解
    ka, kb = {r["key"]: r for r in A}, {r["key"]: r for r in B}
    groups = defaultdict(list)
    for k in set(ka) | set(kb):
        a, b = ka.get(k), kb.get(k)
        ta, tb = a is not None and not a["skip"], b is not None and not b["skip"]
        if a is None:
            g = f"{lb} だけで検出" + ("→取引" if tb else "→見送り")
        elif b is None:
            g = f"{la} だけで検出" + ("→取引" if ta else "→見送り")
        elif ta and tb:
            g = "両方で取引（結果が同じ）" if abs(a["net"] - b["net"]) < 1e-9 else "両方で取引（入り方か結果が違う）"
        elif ta:
            g = f"{la} は取引、{lb} は見送り"
        elif tb:
            g = f"{la} は見送り、{lb} は取引"
        else:
            g = "両方で見送り"
        groups[g].append((a, b))
    out += ["### 同じブレイクごとの分解", "", "取引の平均 Net R。かっこ内は件数・合計と、日単位ブートストラップ 95% 区間。", "",
            f"| 区分 | 件数 | {la} の平均 Net R | {lb} の平均 Net R |", "|---|---|---|---|"]
    order = ["両方で取引（結果が同じ）", "両方で取引（入り方か結果が違う）", f"{la} は取引、{lb} は見送り", f"{la} は見送り、{lb} は取引",
             f"{la} だけで検出→取引", f"{la} だけで検出→見送り", f"{lb} だけで検出→取引", f"{lb} だけで検出→見送り", "両方で見送り"]
    for g in order:
        v = groups.get(g, [])
        if not v:
            continue
        ma = [a for a, _ in v if a is not None and not a["skip"]]
        mb = [b for _, b in v if b is not None and not b["skip"]]

        def f(m):
            if not m:
                return "—"
            x = [r["net"] for r in m]
            lo, hi = boot_mean(m, rng)
            return f"{np.mean(x):+.3f}R（{len(x)}件、合計 {np.sum(x):+.1f}R、{lo:+.3f}〜{hi:+.3f}）"
        out.append(f"| {g} | {len(v)} | {f(ma)} | {f(mb)} |")
    out.append("")

    # 銘柄・向き・期間
    for nm, keyf in (("銘柄", lambda r: r["sym"]), ("向き", lambda r: r["dir"]), ("期間", lambda r: period(r["t0"]))):
        vals = sorted({keyf(r) for r in A + B})
        if len(vals) < 2:
            continue
        out += [f"### {nm}ごと", "", f"| {nm} | {la}：取引・平均 Net R（95% 区間） | {lb}：取引・平均 Net R（95% 区間） |", "|---|---|---|"]
        for v in vals:
            sa = stats([r for r in A if keyf(r) == v], rng)
            sb = stats([r for r in B if keyf(r) == v], rng)
            g = lambda s: f"{s['n']}・{s['mean']:+.3f}R（{s['lo']:+.3f}〜{s['hi']:+.3f}）" if s["n"] else "0"  # noqa: E731
            out.append(f"| {v} | {g(sa)} | {g(sb)} |")
        out.append("")

    # 見送りの理由
    ca, cb = Counter(r["skip"] or "取引" for r in A), Counter(r["skip"] or "取引" for r in B)
    reasons = ["時間帯", "窓", "否定", "構造なし", "タイムアウト", "SL近すぎ", "RR不足", "取引"]
    out += ["### 見送りの理由（1h の確定ブレイクの行き先）", "", "| 版 | " + " | ".join(reasons) + " | 計 |", "|" + "---|" * (len(reasons) + 2)]
    for lab, c, rows in ((la, ca, A), (lb, cb, B)):
        out.append(f"| {lab} | " + " | ".join(str(c.get(x, 0)) for x in reasons) + f" | {len(rows)} |")
    out.append("")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--la", default="v1.5")
    ap.add_argument("--lb", default="v1.6")
    ap.add_argument("--name", required=True)
    a = ap.parse_args()
    rng = np.random.default_rng(SEED)
    da, db = ROOT / a.a, ROOT / a.b
    out = [f"# {a.la} と {a.lb} の比較（探索期間）", "",
           "データは Dukascopy（bid）。スプレッドを入値に含む。区間は日単位ブートストラップ 95%（2,000回、シード固定）。"
           "探索期間：2025-01〜2026-04-27、2026-09-01〜11-15（1分足のある範囲）。保留期間・確認期間は含まない。"
           "PF＝勝ちの合計 R ÷ 負けの合計 R。最大DD＝取引を時刻順に並べた累積 R の、最大の落ち込み。", "",
           f"- {a.la}：`{a.a}`", f"- {a.lb}：`{a.b}`", ""]
    compare(load(da / "trades_1m.csv"), load(db / "trades_1m.csv"), a.la, a.lb, rng, out, "XAUUSD＋EURUSD・1分足")
    compare(load(da / "trades_1m_JPNIDXJPY.csv"), load(db / "trades_1m_JPNIDXJPY.csv"), a.la, a.lb, rng, out, "日経・1分足")
    if (da / "trades_5m.csv").exists() and (db / "trades_5m.csv").exists():
        out += ["**以下は5分足による粗い近似。** 1分足の構造が見えないので、手法の成績とはしない（パイプラインの動作確認）。", ""]
        compare(load(da / "trades_5m.csv"), load(db / "trades_5m.csv"), a.la, a.lb, rng, out, "XAUUSD＋EURUSD・5分足の近似（2015〜2022 を含む探索期間）")
    p = ROOT / f"studies/09-eq-break-method/results/compare_{a.name}.md"
    p.write_text("\n".join(out) + "\n")
    print("\n".join(out))


if __name__ == "__main__":
    main()
