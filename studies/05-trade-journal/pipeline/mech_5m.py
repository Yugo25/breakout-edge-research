"""機械的な検証：17銘柄の第7版のブレイク事象で、5分足の確認エントリーとブレイク足の形を調べる（探索的）。

使い方: python3 studies/05-trade-journal/pipeline/mech_5m.py
出力:   studies/05-trade-journal/results/mech_5m.csv（1行 = 1事象）、mech_5m.out

期間：5分足がある 2026-10-11〜11-06（OANDA）。決着まで24時間を見られる事象だけ。
成果は R 単位（TP=1R）。スプレッドは引いていない（3つの入り方を同じ事象で比べるため）。
"""
import csv
import math

from common import RESULTS, SYMBOLS, entries_5m, first_5m, load, shape

from breakout.aoi import detect_events

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def tally(rows, key):
    xs = [r[key] for r in rows if r[key] is not None]
    k = sum(1 for x in xs if x > 0)
    lo, hi = wilson(k, len(xs))
    return f"{k}/{len(xs)} 勝ち（{k / len(xs):.1%}、CI {lo:.1%}〜{hi:.1%}）、合計 {sum(xs):+.0f}R、1件あたり {sum(xs) / len(xs):+.3f}R" if xs else "0件"


def main():
    rows = []
    for sym in SYMBOLS:
        h1, m5 = load(sym, "1h"), load(sym, "5m")
        events, _, _ = detect_events(h1)
        for e in events:
            b = e["b"]
            if b + 1 >= len(h1) or h1[b]["t"] < m5[0]["t"]:
                continue
            k0 = first_5m(m5, h1[b]["t"] + 3600)
            if k0 >= len(m5) or m5[k0]["t"] != h1[b]["t"] + 3600:
                continue                      # ブレイク足の直後の5分足がない（休場など）
            d, A = (1 if e["dir"] == "long" else -1), e["atr"]
            s = shape(h1[b], d, A)
            r = entries_5m(h1[b], d, A, m5, k0)
            if s is None or r["base"] is None and r["risk_atr"] is None:
                continue
            rows.append(dict(sym=sym, time_utc=e["time_utc"], dir=e["dir"], chain=int(e["chain"]), n_react=e["n_react"],
                             **{k: round(v, 4) for k, v in s.items()}, **r))
    keys = list(rows[0].keys())
    with open(RESULTS / "mech_5m.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)

    say(f"事象 {len(rows)}件（{len(SYMBOLS)}銘柄、2026-10-12〜11-05 のブレイク足、OANDA、第7版）")
    say(f"  連続事象（chain）を除くと {sum(1 for r in rows if not r['chain'])}件")
    for label, sub in (("全事象", rows), ("chain を除く", [r for r in rows if not r["chain"]])):
        say(f"\n== {label} ==")
        say(f"基準（ブレイク足の終値で入る）     : {tally(sub, 'base')}")
        say(f"確認（5分足の終値が極値を越えて入る）: {tally(sub, 'confirm')}")
        say(f"確認のあと指値（終値まで戻ったら）   : {tally(sub, 'limit')}（取り逃しは0R）")
        trig = [r for r in sub if r["triggered"]]
        notrig = [r for r in sub if not r["triggered"]]
        say(f"確認が出た {len(trig)}件の基準: {tally(trig, 'base')}")
        say(f"確認が出なかった {len(notrig)}件の基準: {tally(notrig, 'base')}")
        ex = sorted(r["conf_extra_atr"] for r in trig)
        if ex:
            say(f"確認エントリーの不利な幅（ATR）中央値 {ex[len(ex) // 2]:.2f}、待ち時間の中央値 {sorted(r['conf_wait_min'] for r in trig)[len(trig) // 2]:.0f}分")

    say("\n== ブレイク足の形と基準の成果（全事象）。区切りは丸い値を事前に決めた ==")
    for name, cut in (("wick_dir", 0.25), ("size_atr", 1.0), ("body_ratio", 0.6)):
        a = [r for r in rows if r[name] >= cut]
        b = [r for r in rows if r[name] < cut]
        say(f"{name}>={cut}: {tally(a, 'base')}")
        say(f"{name}< {cut}: {tally(b, 'base')}")
    good = [r for r in rows if r["size_atr"] >= 1.0 and r["wick_dir"] < 0.25]
    rest = [r for r in rows if not (r["size_atr"] >= 1.0 and r["wick_dir"] < 0.25)]
    say(f"1ATR以上かつ髭25%未満: {tally(good, 'base')}")
    say(f"それ以外            : {tally(rest, 'base')}")
    say(f"1ATR以上かつ髭25%未満 × 確認: {tally(good, 'confirm')}")
    (RESULTS / "mech_5m.out").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
