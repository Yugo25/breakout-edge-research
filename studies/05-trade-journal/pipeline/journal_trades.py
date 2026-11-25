"""実トレード41件（2026-10-04〜11-05）のブレイク足の形と、5分足の確認エントリーを調べる（記述的）。

使い方: python3 studies/05-trade-journal/pipeline/journal_trades.py
入力:   data/trades-journal-2026-11.csv（Notion の記録と画像から作った一覧。ブレイク足の時刻は画像と OANDA の足で特定）
出力:   studies/05-trade-journal/results/journal_features.csv、journal_trades.out

結果（result_pct）は本人の口座での損益（1%リスクに対する%、つまり R にほぼ等しい）。
形と5分足は OANDA のデータで測る（本人の口座の価格とは、指数で数十ポイントずれることがある）。
5分足は 2026-10-11 からしかないため、#1〜#8 は形だけ。
"""
import csv
import datetime as dt
import math

from common import RESULTS, TRADES, entries_5m, first_5m, load, shape
from scipy.stats import fisher_exact, mannwhitneyu

from breakout.aoi import detect_events

UTC = dt.timezone.utc
lines = []


def say(s=""):
    lines.append(s)
    print(s)


def ts(s):
    return dt.datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=UTC).timestamp()


def wilson(k, n, z=1.96):
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def main():
    cache, rows = {}, []
    for r in csv.DictReader(open(TRADES)):
        sym, d = r["sym"], (1 if r["dir"] == "L" else -1)
        if sym not in cache:
            h1 = load(sym, "1h")
            ev = detect_events(h1)[0]
            cache[sym] = (h1, load(sym, "5m"), {(h1[e["b"]]["t"], e["dir"]): e for e in ev})
        h1, m5, v7 = cache[sym]
        tb = ts(r["brk_open_utc"])
        i = next(k for k, x in enumerate(h1) if x["t"] == tb)
        trs = [max(h1[k]["h"], h1[k - 1]["c"]) - min(h1[k]["l"], h1[k - 1]["c"]) for k in range(i - 14, i)]
        A = sum(trs) / 14                       # ブレイク足の直前14本の ATR
        res = float(r["result_pct"])
        out = dict(id=int(r["id"]), sym=sym, dir=r["dir"], result=res, win=int(res > 0), full_loss=int(res <= -0.9),
                   rule_ok=r["rule_ok"], entry_delay_min=(ts(r["entry_utc"]) - tb - 3600) / 60, **shape(h1[i], d, A))
        e7 = v7.get((tb, "long" if d == 1 else "short"))
        out.update(aoi_grade=r["aoi_grade"], touch=r["touch"], aoi_bars=r["aoi_bars"], market=r["market"],
                   v7_match=int(e7 is not None), v7_react=e7["n_react"] if e7 else None,
                   v7_formation=e7["formation"] if e7 else None)
        out.update(base=None, confirm=None, limit=None, triggered=None, conf_wait_min=None, conf_extra_atr=None, risk_atr=None)
        if h1[i]["t"] >= m5[0]["t"]:
            k0 = first_5m(m5, tb + 3600)
            out.update(entries_5m(h1[i], d, A, m5, k0))
            out["conf_before_entry"] = int(out["triggered"] == 1 and out["conf_wait_min"] <= out["entry_delay_min"])
        rows.append(out)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(RESULTS / "journal_features.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()})

    n, wins = len(rows), sum(r["win"] for r in rows)
    say(f"実トレード {n}件（2026-10-04〜11-05）: 勝ち（結果>0）{wins}件、全損（<=-0.9%）{sum(r['full_loss'] for r in rows)}件、"
        f"合計 {sum(r['result'] for r in rows):+.2f}%")
    say("\n== ブレイク足の形：勝ちと勝ち以外の中央値（Mann-Whitney）==")
    for name in ["size_atr", "body_atr", "body_ratio", "wick_dir", "wick_opp"]:
        a = sorted(r[name] for r in rows if r["win"])
        b = sorted(r[name] for r in rows if not r["win"])
        say(f"{name:10s} 勝ち {len(a)}件 {a[len(a) // 2]:.2f} | 勝ち以外 {len(b)}件 {b[len(b) // 2]:.2f} | p={mannwhitneyu(a, b).pvalue:.2f}")

    say("\n== 区切りごとの勝率（区切りは丸い値。髭25%は数値を一度見たあとに置いたので、確かめではなく記述）==")
    def split(label, f):
        a = [r for r in rows if f(r)]
        b = [r for r in rows if not f(r)]
        ka, kb = sum(r["win"] for r in a), sum(r["win"] for r in b)
        la, ha = wilson(ka, len(a))
        lb, hb = wilson(kb, len(b))
        p = fisher_exact([[ka, len(a) - ka], [kb, len(b) - kb]]).pvalue
        say(f"{label}: 該当 {ka}/{len(a)}（{ka / len(a):.0%}、{la:.0%}〜{ha:.0%}）平均 {sum(r['result'] for r in a) / len(a):+.2f}% | "
            f"非該当 {kb}/{len(b)}（{kb / len(b):.0%}、{lb:.0%}〜{hb:.0%}）平均 {sum(r['result'] for r in b) / len(b):+.2f}% | Fisher p={p:.2f}")
    split("進行方向の髭 >= 25%", lambda r: r["wick_dir"] >= 0.25)
    split("大きさ >= 1ATR", lambda r: r["size_atr"] >= 1.0)
    split("実体 >= 60%", lambda r: r["body_ratio"] >= 0.6)
    split("1ATR以上かつ髭25%未満", lambda r: r["size_atr"] >= 1.0 and r["wick_dir"] < 0.25)

    S = [r for r in rows if r["triggered"] is not None]
    say(f"\n== 5分足での比較（5分足がある {len(S)}件。OANDA の足で、SL=ブレイク足の反対側±0.05ATR、TP=1R、24時間）==")
    def tally(key, sub):
        xs = [r[key] for r in sub if r[key] is not None]
        return f"{sum(1 for x in xs if x > 0)}/{len(xs)} 勝ち、合計 {sum(xs):+.0f}R"
    say(f"基準（ブレイク足の終値で入る）: {tally('base', S)}")
    say(f"確認（5分足の終値が極値を越えて入る）: {tally('confirm', S)}（確認が出ず見送り {sum(1 for r in S if not r['triggered'])}件）")
    say(f"確認のあと指値: {tally('limit', S)}")
    say("確認が出なかった件: " + ", ".join(f"#{r['id']}（基準 {r['base']}、実際 {r['result']:+.2f}%）" for r in S if not r["triggered"]))
    diff = [r for r in S if r["base"] is not None and r["confirm"] is not None and r["base"] != r["confirm"]]
    say("基準と確認で結果が分かれた件: " + ", ".join(f"#{r['id']}（基準 {r['base']:+d}、確認 {r['confirm']:+d}）" for r in diff))
    ex = sorted(r["conf_extra_atr"] for r in S if r["triggered"])
    say(f"確認エントリーは基準より中央値 {ex[len(ex) // 2]:.2f}ATR 不利な価格（{len(ex)}件）")
    late = [r for r in S if r["entry_delay_min"] > 0]
    say(f"本人が終値より後に入った {len(late)}件のうち、入る前に5分足の確認が出ていた件: {sum(r['conf_before_entry'] for r in late)}件")

    say("\n== AOI：本人の評価・反応回数・形成本数と結果 ==")
    for g in ("S", "A", "B", "C", ""):
        sub = [r for r in rows if r["aoi_grade"] == g]
        if sub:
            say(f"評価 {g or '未記入'}: {len(sub)}件、勝ち {sum(r['win'] for r in sub)}件、平均 {sum(r['result'] for r in sub) / len(sub):+.2f}%")
    a = [r for r in rows if r["aoi_grade"] in ("S", "A")]
    b = [r for r in rows if r["aoi_grade"] in ("B", "C")]
    ka, kb = sum(r["win"] for r in a), sum(r["win"] for r in b)
    say(f"S・A {ka}/{len(a)} 勝ち vs B・C {kb}/{len(b)} 勝ち: Fisher p={fisher_exact([[ka, len(a) - ka], [kb, len(b) - kb]]).pvalue:.3f}"
        "（記述。評価は本人の主観、B・C の6件のうち1件は規則違反）")
    T = [r for r in rows if r["touch"] != ""]
    for label, f in (("反応5回以上", lambda r: int(r["touch"]) >= 5), ("形成40本以上", lambda r: int(r["aoi_bars"]) >= 40)):
        a = [r for r in T if f(r)]
        b = [r for r in T if not f(r)]
        say(f"{label}（記録のある{len(T)}件）: 該当 {sum(r['win'] for r in a)}/{len(a)} 勝ち | 非該当 {sum(r['win'] for r in b)}/{len(b)} 勝ち")
    m = [r for r in rows if r["v7_match"]]
    say(f"第7版（機械）が同じ足・同じ向きでブレイクを検出: {len(m)}/{len(rows)}件。"
        f"検出あり 勝ち {sum(r['win'] for r in m)}/{len(m)}、平均 {sum(r['result'] for r in m) / len(m):+.2f}% | "
        f"検出なし 勝ち {sum(r['win'] for r in rows if not r['v7_match'])}/{len(rows) - len(m)}、"
        f"平均 {sum(r['result'] for r in rows if not r['v7_match']) / (len(rows) - len(m)):+.2f}%")

    say("\n== 1件ずつ ==")
    for r in rows:
        say(f"#{r['id']:2d} {r['sym']:9s} {r['dir']} 結果{r['result']:+.2f}% 大きさ{r['size_atr']:.2f}ATR 実体{r['body_ratio']:.2f} "
            f"進行方向の髭{r['wick_dir']:.2f} 遅れ{r['entry_delay_min']:.0f}分 | 基準{r['base']} 確認{r['confirm']} 確認まで{r['conf_wait_min']}分")
    (RESULTS / "journal_trades.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
