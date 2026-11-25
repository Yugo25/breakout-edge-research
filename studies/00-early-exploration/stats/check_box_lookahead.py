"""箱の事象の先読み検査: ブレイク足の次の1本までで切ったデータで作り直し、特徴量が一致するか。"""
import csv, random, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, 'stats')
import build_box_events as bx
rows = [r for r in csv.DictReader(open('studies/00-early-exploration/stats/box_events.csv')) if r['split'] == 'explore']
random.seed(3); bad = 0
keys = ['box_top', 'box_bot', 'height_atr', 'duration', 'touches_broken', 'touches_other', 'risk_atr', 'dir']
for r in random.sample(rows, 50):
    bars = bx.load(Path('data/ohlcv-1h-oanda') / f"{r['symbol']}.json")
    tb = int(dt.datetime.strptime(r['time_utc'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone.utc).timestamp())
    i = next(k for k, b in enumerate(bars) if b['t'] == tb)
    ev = [e for e in bx.build(r['symbol'], bars[:i + 2]) if e['time_utc'] == r['time_utc']]
    if not ev:
        print('MISSING', r['symbol'], r['time_utc']); bad += 1; continue
    for k in keys:
        a, b = r[k], ev[0][k]
        if (str(a) != str(b)) and not (k not in ('dir',) and abs(float(a) - float(b)) < 1e-9):
            print('DIFF', r['symbol'], r['time_utc'], k, a, b); bad += 1
print('checked 50, problems', bad)
