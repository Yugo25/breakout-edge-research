"""検出を、線の比較 第1回（studies/06-aoi-v8-detection/results/compare_review/）の本人の答えと照らし合わせる。

各出題で、本人が選んだ線を「正しい線」とする：第7版を選んだ → 第7版の帯、第8版を選んだ → 第8版の線、
同じくらい → どちらでもよい、どちらも違う → メモの価格（1508・1775）、価格がなければ「事象なし」が正しい。
判定した足の前後 ±2 本で同じ向きの事象を探し、線が正しい線の ±match×ATR にあるかを数える。
使い方: python3 studies/06-aoi-v8-detection/pipeline/check_compare.py [algo=v8|v81] [match=0.25] [key=value ...]
"""
import collections
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli  # noqa: E402
from breakout.data import load_bars  # noqa: E402

D = ROOT / "studies/06-aoi-v8-detection/results/compare_review"
NOTE_PRICE = {"c1-q08": 1508.0, "c1-q18": 1775.0}


def targets(k, verdict):
    """正しい線の価格の範囲の一覧（空なら「事象なし」が正しい）。"""
    v7 = (float(k["v7_bot"]), float(k["v7_top"]))
    v8 = None if not k["v8_line"] else (float(k["v8_line"]),) * 2
    pick = {"a": k["A"], "b": k["B"]}.get(verdict)
    if pick == "第7版":
        return [v7]
    if pick == "第8版":
        return [v8]
    if verdict == "same":
        return [x for x in (v7, v8) if x]
    if k["id"] in NOTE_PRICE:
        return [(NOTE_PRICE[k["id"]],) * 2]
    return []


def run(argv):
    mod, p, name, ex = cli.parse(argv, extra=("match",))
    match = float(ex.get("match", 0.25))
    bars = load_bars()
    ans = {r["id"]: r for r in csv.DictReader(open(D / "round1_answers.csv"))}
    res, rows = collections.Counter(), []
    for k in csv.DictReader(open(D / "round1_key.csv")):
        b, A = int(k["b"]), float(k["atr"])
        tg = targets(k, ans[k["id"]]["verdict"])
        ev, _ = mod.detect(bars, p, range(b - 2, b + 3))
        ev = [e for e in ev if e["dir"] == k["dir"]]
        if not tg:
            cat = "正（事象なし）" if not ev else "誤（事象あり）"
        elif not ev:
            cat = "なし"
        elif any(lo - match * A <= e["L"] <= hi + match * A for e in ev for lo, hi in tg):
            cat = "正（線が合う）"
        else:
            cat = "誤（別の線）"
        res[cat] += 1
        rows.append((k["id"], k["layer"], ans[k["id"]]["verdict"], tg, [round(e["L"], 3) for e in ev], cat))
    return res, rows, name, p


if __name__ == "__main__":
    res, rows, name, p = run(sys.argv[1:])
    print("algo", name, "params", p)
    for r in rows:
        print(" ", *r)
    print("result", dict(res))
