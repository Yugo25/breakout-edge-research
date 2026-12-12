"""裁量の相棒（ヘルパー）用の測定：1本の 1h ブレイクについて、手順書 第1版の数値・関門・採点を出す。

本人がブレイクを見て送ってきたとき（銘柄・確定の時刻・線の価格・チャート画像）、Claude はこのスクリプトで数値を出してから
議論する（手順は docs/method/discussion-protocol.md）。研究と同じ定義で測るため、R6 の検出（src/breakout/eqrebound.py）を
そのまま使い、D・rel・強い足は RP-014 の run.py（studies/17-rp014-relative-overshoot/pipeline/run.py）と同じ式で計算する。

入力：TradingView の get-ohlcv の結果（format=columns の {"bars": {t,o,h,l,c}}、またはその bars だけ、または行の一覧）。
最後の足がまだできかけなら、その足は使わない（--close を渡さないとき）。

使い方：
    python3 tools/partner/measure.py bars.json --symbol XAUUSD --close "2026-12-11 09:00" --line 3790.9
    （--dir long|short、--spread 0.30、--now "2026-12-11 09:04"、--s1/--s2（R6 が線を認めないときの手動のスイング）、--json）

出力の数値はすべて 1h ATR(14)（ブレイク足の1本前まで。A）の単位。
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout import eqrebound as RB  # noqa: E402

NY = ZoneInfo("America/New_York")
BODY_MIN, RATIO_MIN = 0.9354, 0.5     # 強い足（RP-014 計画 §2、手順書 §4 ステップ2）
REL_SHALLOW = 0.3                     # 浅い越え（手順書 §6 項目1）
D_DEEP = 2.5                          # 押しの深さ（手順書 §6 項目6、A*）
LINE_TOL = 0.5                        # 本人の線と R6 の線の差がこれ×A 以内なら同じ線とみなす
SYMBOL_PTS = {"XAUUSD": 2, "SPX500USD": 1, "SPX500": 1, "SPX": 1}   # 手順書 §6 項目3


def load_bars(path):
    """get-ohlcv の結果を dict(t, o, h, l, c) の一覧にする（列でも行でも可）。"""
    raw = json.loads(Path(path).read_text())
    b = raw.get("bars", raw) if isinstance(raw, dict) else raw
    if isinstance(b, dict):
        return [dict(t=int(b["t"][i]), o=b["o"][i], h=b["h"][i], l=b["l"][i], c=b["c"][i]) for i in range(len(b["t"]))]
    return [dict(t=int(x["t"]), o=x["o"], h=x["h"], l=x["l"], c=x["c"]) for x in b]


def ny_to_epoch(s):
    """"YYYY-MM-DD HH:MM"（NY 時間）を UNIX 秒に。"""
    return int(datetime.strptime(s, "%Y-%m-%d %H:%M").replace(tzinfo=NY).timestamp())


def epoch_to_ny(t):
    return datetime.fromtimestamp(t, NY).strftime("%Y-%m-%d %H:%M")


def find_break_bar(bars, close_ny=None, now=None):
    """ブレイク足の位置。close_ny（確定の時刻、NY）があれば、終わりがその時刻の足。なければ、できあがった最後の足。"""
    if close_ny:
        tc = ny_to_epoch(close_ny)
        for i, x in enumerate(bars):
            if x["t"] + 3600 == tc:
                return i
        raise SystemExit(f"確定 {close_ny}（NY）で終わる 1h 足がデータにない")
    now = now if now is not None else datetime.now(timezone.utc).timestamp()
    i = len(bars) - 1
    while i > 0 and bars[i]["t"] + 3600 > now:
        i -= 1
    return i


def _nearest_level(Hd, b, top, look=160, k=2):
    """ブレイク足の高値（向きをそろえた値）より上で、いちばん近い 1h の山（左右 k 本以上の高値）。TP の候補。"""
    best = None
    for p in range(max(k, b - look), b - k):
        hp = Hd[p]
        if hp > top and all(Hd[p - j] <= hp and Hd[p + j] <= hp for j in range(1, k + 1)):
            if best is None or hp < best[1]:
                best = (p, hp)
    return best


def measure(bars, b, direction=None, line=None, symbol=None, spread=None, now=None, s1=None, s2=None):
    t = np.array([x["t"] for x in bars], float)
    O, H, L, C = (np.array([x[k] for x in bars], float) for k in "ohlc")
    events, A_all = RB.detect(bars)
    A = float(A_all[b - 1])
    cand = [e for e in events if e["b"] == b and (direction is None or e["dir"] == direction)]
    if line is not None:
        cand = [e for e in cand if abs(e["L"] - line) <= LINE_TOL * A]
        cand.sort(key=lambda e: abs(e["L"] - line))
    r6 = cand[0] if cand else None

    out = dict(symbol=symbol, close_ny=epoch_to_ny(int(t[b]) + 3600), A=A,
               bar=dict(o=O[b], h=H[b], l=L[b], c=C[b]), r6=r6 is not None, notes=[])
    if r6 is not None:
        d = 1 if r6["dir"] == "long" else -1
        ell, i1, i2, gap = r6["L"], r6["s1"], r6["s2"], r6["gap"]
        out.update(dir=r6["dir"], line=ell, line_given=line, s1_ny=epoch_to_ny(int(t[i1])), s2_ny=epoch_to_ny(int(t[i2])))
        if line is not None and abs(ell - line) > 0.05 * A:
            out["notes"].append(f"本人の線 {line} と R6 の線 {ell:.5g} の差 {abs(ell - line) / A:.2f}A。数値は R6 の線で計算")
    else:
        if line is None or direction is None:
            out["notes"].append("この足で R6 が認める EQ のブレイクがない。--line と --dir を渡すと手動で測る")
            out.update(dir=direction, line=line, N1_suspect=True)
            return out
        d = 1 if direction == "long" else -1
        ell = line
        gap = bool(O[b] > ell + RB.P_REB6["gapA"] * A) if d == 1 else bool(O[b] < ell - RB.P_REB6["gapA"] * A)
        out.update(dir=direction, line=ell, line_given=line, N1_suspect=True)
        out["notes"].append("R6 はこの線をこの足の EQ ブレイクと認めない（N1 の疑い。線の定義 1〜8 を本人と確かめる）")
        if s1 and s2:
            i1 = next(i for i, x in enumerate(bars) if x["t"] == ny_to_epoch(s1))
            i2 = next(i for i, x in enumerate(bars) if x["t"] == ny_to_epoch(s2))
            out.update(s1_ny=s1, s2_ny=s2)
            out["notes"].append("D は本人が指定したスイング（--s1・--s2、足の始まりの時刻）で計算した参考値")
        else:
            i1 = i2 = None

    body = abs(C[b] - O[b])
    rng = H[b] - L[b]
    x_body = body / A
    ratio = body / rng if rng > 0 else 0.0
    strong = x_body >= BODY_MIN and ratio >= RATIO_MIN
    u_H = ((H[b] - ell) if d == 1 else (ell - L[b])) / A
    closed_beyond = bool(C[b] > ell) if d == 1 else bool(C[b] < ell)
    if i1 is not None:
        lo = L if d == 1 else -H
        D = (d * ell - lo[i1:i2 + 1].min()) / A
        rel = u_H / D if D > 0 else None
    else:
        D = rel = None

    tc = int(t[b]) + 3600
    hm = datetime.fromtimestamp(tc, NY)
    mins = hm.hour * 60 + hm.minute
    weekend_open = bool(b >= 1 and t[b] - t[b - 1] > RB.GAP_S)
    now_ts = now if now is not None else datetime.now(timezone.utc).timestamp()
    elapsed = (now_ts - tc) / 60

    Hd = H if d == 1 else -L
    top = Hd[b]
    lvl = _nearest_level(Hd, b, top)
    if lvl is not None:
        out["tp_level"] = dict(price=d * lvl[1], at_ny=epoch_to_ny(int(t[lvl[0]])), dist_from_close_A=(lvl[1] - d * C[b]) / A)

    gates = {
        "N4 時間帯": 12 * 60 <= mins < 17 * 60 or weekend_open,
        "N5 実体なし": not closed_beyond,
        "N6 窓": bool(gap),
        "N8 時間切れ（30分）": elapsed > 30,
    }
    sym_key = (symbol or "").upper().replace("OANDA:", "")
    c = (spread / A) if spread is not None else None
    if c is not None:
        gates["N3 コスト"] = c > 0.05
    if not strong:
        it1 = 0
    elif rel is None:
        it1 = None                    # 強い足だが D が測れない（R6 外の線でスイング未指定）
    else:
        it1 = 4 if rel <= REL_SHALLOW else 1
    items = {
        "1 ブレイクの型": it1,
        "2 15分以内に入れそう": 2 if elapsed <= 15 else 0,
        "3 銘柄": SYMBOL_PTS.get(sym_key, 0),
        "4 コスト比 c ≤ 0.03": (1 if c <= 0.03 else 0) if c is not None else None,
        "5 NY 01〜11時": 1 if 60 <= mins <= 11 * 60 else 0,
        "6 D ≥ 2.5A": (1 if D >= D_DEEP else 0) if D is not None else None,
    }
    known = [v for v in items.values() if v is not None]
    score = sum(known)
    grade = "A" if score >= 8 else ("B" if score >= 6 else "C")
    core = items["1 ブレイクの型"] == 4
    out.update(x_body=x_body, ratio=ratio, strong=strong, u_H=u_H, D=D, rel=rel, gap=bool(gap),
               closed_beyond=closed_beyond, weekend_open=weekend_open, elapsed_min=elapsed, c=c,
               gates=gates, items=items, score=score, score_max_known=sum(
                   {"1 ブレイクの型": 4, "2 15分以内に入れそう": 2, "3 銘柄": 2, "4 コスト比 c ≤ 0.03": 1,
                    "5 NY 01〜11時": 1, "6 D ≥ 2.5A": 1}[k] for k, v in items.items() if v is not None),
               grade=grade, core=core,
               verdict=("見送り：" + "・".join(k for k, v in gates.items() if v)) if any(gates.values())
               else ("見送り：N12（核の条件なし）" if not core else ("見送り：N12（等級 C）" if grade == "C" else f"執行へ（等級 {grade}）")))
    if items["4 コスト比 c ≤ 0.03"] is None:
        out["notes"].append("スプレッド未入力：項目4・N3 は未評価（点は 0 として数えていない）")
    return out


def fmt(r):
    f = lambda v, n=2: "—" if v is None else (f"{v:.{n}f}" if isinstance(v, float) else str(v))  # noqa: E731
    L = [f"{r.get('symbol') or ''} {r.get('dir') or ''}  確定 {r['close_ny']}（NY）  線 {f(r.get('line'), 5)}  A＝{r['A']:.5g}",
         f"R6 が認める線：{'はい' if r['r6'] else 'いいえ（N1 の疑い）'}" + (f"（スイング {r.get('s1_ny')}・{r.get('s2_ny')}）" if r.get("s1_ny") else "")]
    if "x_body" in r:
        L += [f"実体÷A {f(r['x_body'])}・実体÷値幅 {f(r['ratio'])} → {'強い足' if r['strong'] else '弱い足'}",
              f"越え u_H {f(r['u_H'])}A・押しの深さ D {f(r['D'])}A・rel {f(r['rel'])}"
              + (f"・コスト比 c {f(r['c'], 3)}" if r.get("c") is not None else ""),
              f"確定から {f(r['elapsed_min'], 0)} 分" + (f"・直近の 1h の山 {r['tp_level']['price']:.5g}（{r['tp_level']['at_ny']}、終値から {r['tp_level']['dist_from_close_A']:.2f}A）" if r.get("tp_level") else ""),
              "関門：" + "、".join(f"{k} {'×' if v else '○'}" for k, v in r["gates"].items()),
              "採点：" + "、".join(f"{k}＝{f(v)}" for k, v in r["items"].items()) + f" → {r['score']}点（評価できた満点 {r['score_max_known']}）・等級 {r['grade']}・核 {'あり' if r['core'] else 'なし'}",
              f"機械の判定：{r['verdict']}"]
    L += [f"注：{n}" for n in r["notes"]]
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("bars")
    ap.add_argument("--symbol")
    ap.add_argument("--close", help="確定の時刻（NY、'YYYY-MM-DD HH:MM'）＝ブレイク足の終わり")
    ap.add_argument("--line", type=float)
    ap.add_argument("--dir", choices=["long", "short"])
    ap.add_argument("--spread", type=float, help="往復のスプレッドと手数料（価格の単位）")
    ap.add_argument("--now", help="今の時刻（NY、'YYYY-MM-DD HH:MM'）。既定は実際の今")
    ap.add_argument("--s1")
    ap.add_argument("--s2")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    bars = load_bars(a.bars)
    now = ny_to_epoch(a.now) if a.now else None
    b = find_break_bar(bars, a.close, now)
    r = measure(bars, b, a.dir, a.line, a.symbol, a.spread, now, a.s1, a.s2)
    print(json.dumps(r, ensure_ascii=False, default=float, indent=1) if a.json else fmt(r))


if __name__ == "__main__":
    main()
