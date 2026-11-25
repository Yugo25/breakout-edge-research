"""4h 足にしたら、ブレイクの続きとスプレッドの重さがどう変わるか（2026-11-25、探索期間の 2015〜2022 だけ）。

1h 足を UTC の4時間ごとにまとめ、R6・v1.7 の検出を、1h と同じ値（本数）のまま当てる（4h 向けに調整していない）。
P(+1A が先)：ブレイク足の終値から、抜けた向きに +1A が −1A より先に届く割合（24本以内。A はその足の ATR(14)）。
spread/ATR：スプレッド（run.py の SPREADS と同じ）÷ ATR の中央値。
使い方: python3 studies/09-eq-break-method/pipeline/diag_4h.py > studies/09-eq-break-method/results/diag_4h_2026-11-25.txt
"""
import sys, datetime as dt
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[3]; sys.path.insert(0, str(ROOT / 'src'))
from breakout import eqlevel as E, eqrebound as RB
from breakout.data import atr_series, h1_path, load_bars
from breakout.splits import split_of
rng = np.random.default_rng(1)
Y2023 = dt.datetime(2023, 1, 1, tzinfo=dt.timezone.utc).timestamp()
def first_touch(H, L, C, b, d, A, k, hz=24):
    up, dn = C[b] + d * k * A, C[b] - d * k * A
    for j in range(b + 1, min(b + 1 + hz, len(C))):
        hit_up = H[j] >= up if d == 1 else L[j] <= up
        hit_dn = L[j] <= dn if d == 1 else H[j] >= dn
        if hit_up and hit_dn: return 0
        if hit_up: return 1
        if hit_dn: return -1
    return 0
def share(v):
    v = np.array(v); w, l = (v == 1).sum(), (v == -1).sum(); p = w / max(w + l, 1)
    return f"{p:.3f}±{1.96*np.sqrt(p*(1-p)/max(w+l,1)):.3f}({w+l})"
def to4h(bars):
    out = []
    for b in bars:
        k = b['t'] // 14400 * 14400
        if out and out[-1]['t'] == k:
            o = out[-1]; o['h'] = max(o['h'], b['h']); o['l'] = min(o['l'], b['l']); o['c'] = b['c']; o['v'] += b.get('v', 0)
        else:
            out.append(dict(t=k, o=b['o'], h=b['h'], l=b['l'], c=b['c'], v=b.get('v', 0)))
    return out
SPR = {'XAUUSD': 0.35, 'EURUSD': 0.00008, 'SPXUSD': 0.5}
for sym in ['XAUUSD', 'EURUSD', 'SPXUSD']:
    b1 = load_bars(h1_path(sym)); a1 = atr_series(b1)
    for tf, bars in (('1h', b1), ('4h', to4h(b1))):
        atr = atr_series(bars) if tf == '4h' else a1
        H, L, C = (np.array([x[k] for x in bars]) for k in 'hlc')
        T = np.array([x['t'] for x in bars])
        ev = {'R6': RB.detect(bars)[0], 'v1.7': E.detect(bars)[0]}
        keep = lambda b: split_of(bars, b, 25) == 'explore' and bars[b]['t'] < Y2023 and atr[b - 1]
        idx = [b for b in range(200, len(bars) - 30) if keep(b)]
        rb = rng.choice(idx, min(5000, len(idx)), replace=False); rd = rng.choice([1, -1], len(rb))
        sprA = SPR[sym] / np.median([atr[b - 1] for b in idx])
        line = [f"{sym} {tf} 2015-22 spread/ATR {sprA:.3f}", f"rand {share([first_touch(H,L,C,b,d,atr[b-1],1.0) for b,d in zip(rb,rd)])}"]
        for nm, es in ev.items():
            es = [e for e in es if keep(e['b'])]
            x = [first_touch(H, L, C, e['b'], 1 if e['dir']=='long' else -1, e['atr'], 1.0) for e in es]
            yrs = 8.0
            line.append(f"{nm} {share(x)} [{len(es)/yrs:.0f}/yr]")
        print('  '.join(line), flush=True)
