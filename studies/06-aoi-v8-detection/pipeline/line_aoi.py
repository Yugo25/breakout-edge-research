"""AOI 検出 第8版の候補（探索中・未固定）：線ベースの AOI。

本人のフィードバック（studies/06-aoi-v8-detection/feedback/log.md の C1〜C5）から作った試作。研究で固定した第7版（src/breakout/aoi.py）は変えない。
買い（上抜け）で書き、売りは値動きを上下反転して同じ処理を通す（C3：上下で対称）。

- 線 L：AOI の価格。実体（始値・終値の高い方）が越えられなかった線。候補は、直近 form_max 本の足の実体の上端
- 越えた足（リセット・ブレイク共通、C2）：終値、または実体が L + brk×ATR を越えた足
- 離れた足：高値が L − away×ATR より下の足。リセット後、いったん線から離れてから戻った足だけを数える（F2 の 11-03 20:00）
- 反応（C1）：離れた後の足で、高値が L − tol×ATR 以上に届き、実体の上端が L + tol×ATR 以下で止まった足。連続する足も1本ずつ数える
- 形成期間：最初の反応からブレイク足まで form_min〜form_max 本。それより前に反応があれば対象外（第7版の R6 と同じ考え）
- ブレイク：足 b の終値が L + brk×ATR を越える。ATR は判定時点 t = b−1 の値
- はみ出し：離れた後の足で、実体の上端が L + tol×ATR を越えたが、越えた足（brk）には届かない足。線が実体に越えられた証拠として、点数から差し引く
- 点数：反応の本数 − w_poke × はみ出しの本数
- 選択：同じ足で複数の線がブレイクされたら、点数の高い線、同じなら高い線（実体の天井）
- block_stronger（C5、変種）：ブレイク足の終値の上 near×ATR 以内に、点数が同じか高く、まだ越えられていない線があれば事象にしない
"""
import datetime as dt
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.data import atr_series  # noqa: E402

PARAMS = dict(tol=0.1, away=0.5, brk=0.32, min_touch=3, form_min=10, form_max=50, lookback=150,
              block_stronger=False, near=1.0, w_poke=0.0)


def mirror(bars):
    """上下を反転した足（売りの判定を買いの処理で行うため）。"""
    return [dict(t=x["t"], o=-x["o"], h=-x["l"], l=-x["h"], c=-x["c"]) for x in bars]


def body_hi(x):
    return max(x["o"], x["c"])


def crossed(x, L, A, p):
    return x["c"] > L + p["brk"] * A or body_hi(x) > L + p["brk"] * A


def line_state(bars, A, b, L, p):
    """足 b の判定時点（t = b−1 まで）での線 L の状態。反応が min_touch 未満なら None。"""
    lo = max(0, b - p["lookback"])
    r = lo - 1
    for q in range(b - 1, lo - 1, -1):
        if crossed(bars[q], L, A, p):
            r = q
            break
    q0 = next((q for q in range(r + 1, b) if bars[q]["h"] < L - p["away"] * A), None)
    if q0 is None:
        return None
    touches = [q for q in range(q0 + 1, b)
               if bars[q]["h"] >= L - p["tol"] * A and body_hi(bars[q]) <= L + p["tol"] * A]
    if len(touches) < p["min_touch"]:
        return None
    pokes = [q for q in range(q0 + 1, b) if body_hi(bars[q]) > L + p["tol"] * A]
    return dict(L=L, touches=touches, pokes=pokes, score=len(touches) - p["w_poke"] * len(pokes),
                first=touches[0], reset=r, away=q0)


def detect_long(bars, atr, p, b_range):
    events = []
    for b in b_range:
        A = atr[b - 1]
        if not A or b - p["form_max"] < 1:
            continue
        c = bars[b]["c"]
        lines = sorted({body_hi(bars[q]) for q in range(b - p["form_max"], b)})
        states = [s for s in (line_state(bars, A, b, L, p) for L in lines) if s]
        best = None
        for s in states:
            if not (p["form_min"] <= b - s["first"] <= p["form_max"]):
                continue
            if not c > s["L"] + p["brk"] * A:
                continue
            key = (s["score"], s["L"])
            if best is None or key > best[0]:
                best = (key, s)
        if best is None:
            continue
        s = best[1]
        blocker = None
        for s2 in states:      # まだ越えられていない、すぐ上の線（C5）
            if s2["L"] > s["L"] and c <= s2["L"] + p["brk"] * A and s2["L"] - c <= p["near"] * A \
                    and s2["score"] >= s["score"] and b - s2["first"] <= p["form_max"]:
                if blocker is None or s2["score"] > blocker["score"]:
                    blocker = s2
        if blocker is not None and p["block_stronger"]:
            continue
        events.append(dict(b=b, L=s["L"], touches=s["touches"], pokes=s["pokes"], score=s["score"],
                           first=s["first"], formation=b - s["first"],
                           atr=A, blocker=None if blocker is None else blocker["L"],
                           blocker_touches=None if blocker is None else blocker["touches"]))
    return events


def detect(bars, p=PARAMS, b_range=None):
    """両方向の事象。売りの L は元の価格に戻す。"""
    atr = atr_series(bars, 14)
    rng = b_range if b_range is not None else range(p["form_min"] + 1, len(bars))
    out = []
    for d, bs in ((1, bars), (-1, mirror(bars))):
        for e in detect_long(bs, atr, p, rng):
            e["dir"] = "long" if d == 1 else "short"
            e["L"] *= d
            if e["blocker"] is not None:
                e["blocker"] *= d
            e["time_utc"] = dt.datetime.fromtimestamp(bars[e["b"]]["t"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
            out.append(e)
    # 同じ足で買いと売りが両方あれば、反応の多いほう（第7版の R9 と同じ考え）
    by_b = {}
    for e in out:
        if e["b"] not in by_b or e["score"] > by_b[e["b"]]["score"]:
            by_b[e["b"]] = e
    return [by_b[b] for b in sorted(by_b)], atr
