"""先読みの検査: ランダムに選んだ事象について、ブレイク足の次の1本までで切ったデータで作り直し、特徴量が一致するかを確かめる。"""
import csv, random, sys
sys.path.insert(0, 'stats')
import build_events as be
from pathlib import Path
rows = [r for r in csv.DictReader(open('studies/00-early-exploration/stats/events.csv')) if r['split'] == 'explore']
random.seed(1)
sample = random.sample(rows, 40)
feat = [k for k in rows[0] if k[:1] in 'abx' and k[1].isdigit() or k.startswith(('a1','b','x'))]
feat = [k for k in rows[0] if k.split('_')[0] in {f'a{i}' for i in range(1,14)} | {'b1','b2','b3','b4','x1','x2','x4'}]
bad = 0
for r in sample:
    bars = be.load(Path('data/ohlcv-1h-oanda') / f"{r['symbol']}.json")
    import datetime as dt
    tb = int(dt.datetime.strptime(r['time_utc'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone.utc).timestamp())
    bi = next(i for i, b in enumerate(bars) if b['t'] == tb)
    cut = bars[:bi + 2]   # ブレイク足とその次の1本まで（次の足は時刻と約定判定のみ）
    atr = be.atr_series(cut); rv = be.relvol_series(cut); ex = be.excluded_series(cut, atr, rv); ctx = be.htf_context(cut)
    sign = 1 if r['dir'] == 'long' else -1
    evs = be.process_side(r['symbol'], cut if sign > 0 else be.flip(cut), atr, rv, ex, ctx, sign)
    ev = [e for e in evs if e['time_utc'] == r['time_utc']]
    if not ev:
        print('MISSING', r['symbol'], r['time_utc'], r['dir']); bad += 1; continue
    e = ev[0]
    for k in feat:
        a, b = r[k], e[k]
        if (a == '' and b is None): continue
        if a == '' or b is None or abs(float(a) - float(b)) > 1e-9:
            print('DIFF', r['symbol'], r['time_utc'], k, a, b); bad += 1
print('checked', len(sample), 'problems', bad)
