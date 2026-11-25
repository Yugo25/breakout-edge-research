"""全期間を1本ずつ進め、検出AOIを実体でブレイクした足(=機械のシグナル)を列挙する。"""
import csv, sys, datetime as dt, statistics as st
from pathlib import Path
import aoi_detect as m

data = Path(sys.argv[1]) if len(sys.argv) > 1 else m.HERE.parent / "data" / "ohlcv-1h"
start = dt.datetime(2026, 9, 1, tzinfo=dt.UTC).timestamp()

# しきい値: あなたのAOIと一致した線のスコアの最小値
picks = [x['pick']['score'] for x in m.evaluate(data) if x['match']]
thr = min(picks)
print(f'あなたのAOIと一致した線のスコア: 最小{thr} 中央値{st.median(picks)}')

gt = list(csv.DictReader(open(m.HERE / 'ground_truth.csv')))
events = []
for f in sorted(data.glob('*.json')):
    sym = f.stem
    bars = m.load(data, sym)
    last_level_bar = {}
    for i in range(m.LOOKBACK, len(bars)):
        if bars[i]['t'] < start:
            continue
        hist = bars[i - m.LOOKBACK:i]
        a, levels = m.detect(hist)
        p, c = hist[-1]['c'], bars[i]['c']
        lo, hi = sorted((p, c))
        crossed = [l for l in levels if lo < l['level'] < hi and l['score'] >= thr]
        if not crossed:
            continue
        l = crossed[0]
        key = round(l['level'] / (0.5 * a))
        if i - last_level_bar.get(key, -99) < 24:   # 同じ線の24本以内の再ブレイクは除外
            continue
        last_level_bar[key] = i
        d = 'L' if c > p else 'S'
        traded = any(g['symbol'] == sym and g['dir'] == d and abs(float(g['aoi']) - l['level']) <= 0.5 * a
                     and abs(dt.datetime.fromisoformat(g['entry_utc']).replace(tzinfo=dt.UTC).timestamp() - bars[i]['t']) < 12 * 3600
                     for g in gt)
        events.append(dict(symbol=sym, time_utc=dt.datetime.fromtimestamp(bars[i]['t'], dt.UTC).strftime('%Y-%m-%d %H:%M'),
                           dir=d, level=l['level'], score=l['score'], touches=l['touches'],
                           touches_recent=l['touches_recent'], edge=l['edge'], traded=traded))

with open(m.HERE / 'machine_breaks.csv', 'w') as fo:
    w = csv.DictWriter(fo, fieldnames=events[0].keys())
    w.writeheader(); w.writerows(events)
oct_ev = [e for e in events if '2026-10-04' <= e['time_utc'] <= '2026-10-22']
print(f'9/1以降の機械シグナル: {len(events)}件 / うち10/4-10/22: {len(oct_ev)}件 / あなたのトレードと一致: {sum(e["traded"] for e in oct_ev)}件')
for s in sorted({e["symbol"] for e in oct_ev}):
    print(s, sum(1 for e in oct_ev if e['symbol'] == s))
