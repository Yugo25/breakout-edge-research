"""第8版の候補を、段階0で本人が判定した事象（第1版・第3版・第6版・第7版、XAUUSD Dukascopy）と照らし合わせる。

判定した事象の足 b の前後 ±2 本で、同じ向きの事象を第8版の候補で検出し、線が判定した帯の近く（既定 ±0.25×ATR、match= で変更）にあるかを見る。
使い方: python3 studies/06-aoi-v8-detection/pipeline/check_stage0.py [algo=v8|v81] [match=0.25] [key=value ...]
"""
import collections
import csv
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import line_aoi as V  # noqa: E402
import cli  # noqa: E402
from breakout.data import load_bars  # noqa: E402

ROUNDS = [("01-rp001-aoi-breakbar-sem", 1, "第1版"), ("01-rp001-aoi-breakbar-sem", 3, "第3版"), ("01-rp001-aoi-breakbar-sem", 5, "第6版"), ("04-rp004-break-quality", 1, "第7版")]


def items():
    for rp, r, ver in ROUNDS:
        d = ROOT / f"studies/{rp}/results/stage0_review"
        key = {x["id"]: x for x in csv.DictReader(open(d / f"round{r}_key.csv"))}
        for a in csv.DictReader(open(d / f"round{r}_answers.csv")):
            k = key[a["id"]]
            yield dict(ver=ver, id=a["id"], verdict=a["verdict"], note=a["note"], b=int(k["b"]), dir=k["dir"],
                       time=k["time_utc"], top=float(k["zone_top"]), bot=float(k["zone_bot"]))


def classify(bars, it, p, near=0.25, win=2, mod=V):
    ev, atr = mod.detect(bars, p, range(it["b"] - win, it["b"] + win + 1))
    ev = [e for e in ev if e["dir"] == it["dir"]]
    A = atr[it["b"] - 1]
    lo, hi = it["bot"] - near * A, it["top"] + near * A
    same = [e for e in ev if lo <= e["L"] <= hi]
    if same:
        e = min(same, key=lambda e: abs(e["b"] - it["b"]))
        return ("同じ帯" if e["b"] == it["b"] else "同じ帯（足がずれる）"), e
    if ev:
        return "別の線", ev[0]
    return "なし", None


def main():
    mod, p, name, ex = cli.parse(sys.argv[1:], extra=("match",))
    match = float(ex.get("match", 0.25))          # 帯の近さの許容（ATR）
    bars = load_bars()
    tab = collections.defaultdict(collections.Counter)
    rows = []
    for it in items():
        t = dt.datetime.fromtimestamp(bars[it["b"]]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
        assert t == it["time"], (it, t)
        cat, e = classify(bars, it, p, near=match, mod=mod)
        tab[it["verdict"]][cat] += 1
        rows.append(dict(it, cat=cat, L=None if e is None else round(e["L"], 3),
                         n=None if e is None else len(e["touches"])))
    cats = ["同じ帯", "同じ帯（足がずれる）", "別の線", "なし"]
    print("algo", name, "params", p, "match", match)
    for v in ("ok", "maybe", "ng"):
        n = sum(tab[v].values())
        print(f"{v:6s} {n:3d}  " + "  ".join(f"{c} {tab[v][c]}" for c in cats))
    return rows, tab


if __name__ == "__main__":
    rows, _ = main()
    for r in rows:
        if r["verdict"] != "ok":
            print(f"  {r['ver']} {r['id']} {r['verdict']} {r['time']} {r['dir']} 帯 {r['bot']}〜{r['top']} → {r['cat']} {r['L']} 反応{r['n']}  {r['note'][:60]}")
