# 使い方: リポジトリの最上位で python3 tools/mt5/port_check/check_tp.py
"""EA の TP の候補の作り方（Levels と、過去の EQ の線の記録）を Python に写し、exec_ltf.tp_levels を使った執行と、
1分足のある全事象（2025-01〜2026-10）で比べる。比べるのは、執行の結果（見送りの理由・入値・SL・TP）。

EA の作り方：
  1h の山：ブレイク足 b から i 本前（InpLvK < i ≤ InpLvN）の山（高値・実体の上端、左右 InpLvK 本）で、b までの終値が越えていないもの。
          ブレイク足の終値より上のものを、同じ値は1つにまとめて、すべて（EA 1.61）。インジケーターは近い順に6つ（--cap 6 で確かめる）。
  1.60 までの EA は、同じ値を重ねたまま近い順に6つで、入値より上の山を取りこぼす事象が EURUSD で2件あった。
  EQ の線：1時間に1本（買いと売りが同じ足なら買い）を記録する。記録したあとの各時間の終値が上に越えたら「上の TP」から、
          下に越えたら「下の TP」から外す。InpLvN 時間より古いものは捨てる。
"""
import sys, json, gzip
from pathlib import Path
import numpy as np
sys.path.insert(0, "src")
from breakout import eqlevel as E, exec_ltf as X
from breakout.data import load_bars
P = X.P_EXEC
K, N = P["lvl_k"], P["lvl_n"]
SPREAD = {"XAUUSD": 0.35, "EURUSD": 0.00008}


def levels_ea(hi, bt, cl, b, cap=None):
    """EA の Levels（買いの形の配列、添字は時刻順。b がブレイク足）。同じ値は1つにまとめる。cap＝近い順に残す数（EA は無制限、インジケーターは6）。"""
    out = []
    runC = cl[b]
    for i in range(1, N + 1):
        q = b - i
        if q - K < 0:
            break
        if i > K:
            p1 = all(hi[q] >= hi[q - j] and hi[q] >= hi[q + j] for j in range(1, K + 1))
            p2 = all(bt[q] >= bt[q - j] and bt[q] >= bt[q + j] for j in range(1, K + 1))
            if p1 and hi[q] >= runC and hi[q] > cl[b]:
                out.append(hi[q])
            if p2 and bt[q] >= runC and bt[q] > cl[b]:
                out.append(bt[q])
        runC = max(runC, cl[q])
    u = sorted(set(out))
    return np.array(u if cap is None else u[:cap])


def main():
    cap = int(sys.argv[sys.argv.index("--cap") + 1]) if "--cap" in sys.argv else None
    for sym in ["EURUSD", "XAUUSD"]:
        tot = 0
        bars = load_bars(Path(f"data/ohlcv-1h-dukascopy/{sym}.json"))
        o1, h1, l1, c1 = (np.array([x[k] for x in bars], float) for k in "ohlc")
        m = json.load(gzip.open(f"data/ohlcv-1m-dukascopy/{sym}.json.gz"))["bars"]
        m = {k: np.array(m[k], float) for k in "tohlc"}
        ev, _ = E.detect(bars)
        byb = {}
        for e in ev:                                   # 1時間に1本（買いを優先）
            if e["b"] not in byb or e["dir"] == "long":
                byb[e["b"]] = e
        eq = []                                        # EA の記録：[水準, 記録した足, 上の TP に使えるか, 下の TP に使えるか]
        t_first = m["t"][0] + 86400 * 5
        diff = []
        for b in range(len(bars)):
            pc = c1[b]
            eq = [x for x in eq if b - x[1] <= N]
            for x in eq:
                if pc > x[0]: x[2] = False
                if pc < x[0]: x[3] = False
            e = byb.get(b)
            if e is not None and bars[b]["t"] >= t_first and bars[b]["t"] < m["t"][-1] - 86400:
                d = 1 if e["dir"] == "long" else -1
                oo, hh, ll, cc = X.orient(o1, h1, l1, c1, d)
                piv = levels_ea(hh, np.maximum(oo, cc), cc, b, cap)
                eql = np.array(sorted(d * x[0] for x in eq if (x[2] if d == 1 else x[3])))
                O, H, L_, C = X.orient(m["o"], m["h"], m["l"], m["c"], d)
                evx = dict(tb=bars[b]["t"], L=d * e["L"], A=e["atr"], Lb=ll[b], gap=e["gap"])
                ra = X.simulate(m["t"], O, H, L_, C, 1, evx, X.tp_levels(o1, h1, l1, c1, ev, b, d), SPREAD[sym], d, P)
                rb = X.simulate(m["t"], O, H, L_, C, 1, evx, (piv, eql), SPREAD[sym], d, P)
                if ra is not None:
                    tot += 1
                    ka = (ra["skip"], round(float(ra.get("tp", 0)), 6), round(float(ra.get("entry", 0)), 6))
                    kb = (rb["skip"], round(float(rb.get("tp", 0)), 6), round(float(rb.get("entry", 0)), 6))
                    if ka != kb:
                        diff.append((bars[b]["t"], e["dir"], ka, kb))
            if e is not None:
                eq.append([e["L"], b, True, True])
        print(sym, "events", tot, "diff", len(diff))
        for x in diff[:8]:
            print("  ", x)


if __name__ == "__main__":
    main()
