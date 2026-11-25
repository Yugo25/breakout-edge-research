"""判定ページ第2版の出題を作る（studies/00-early-exploration/design/manual-collection-protocol.md §3）。乱数シード固定。

出題の種類:
  cand  機械が検出した箱（ブレイク直前まで。未来は見せない）。等級・理由タグ・引き直し
  pair  2つの箱を比べて「どちらが強いAOIか」
  rep   同じ箱の再出題（上下反転して見せ、価格軸は出さない）。判定の一貫性を測る
出力: items_public.json（ページに埋め込む。答えにつながる情報なし）/ items_key.csv（正解キー・特徴量）
"""
import csv, json, random, sys, datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'stats'))
from build_events import load

random.seed(20261028)
NY = ZoneInfo('America/New_York')
N_BARS, N_4H = 100, 50
SEEN_FROM = dt.datetime(2026, 9, 1, tzinfo=dt.timezone.utc)   # 9〜10月は分析・実トレードで見ているので出題しない

ev = [r for r in csv.DictReader(open(ROOT / 'studies/00-early-exploration/stats/box_events.csv')) if r['split'] != 'purged']
ev = [r for r in ev if dt.datetime.strptime(r['time_utc'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone.utc) < SEEN_FROM]

def cell(r):
    t = int(r['touches_broken']); d = int(r['duration'])
    return (min(t, 5), 0 if d <= 10 else 1 if d <= 13 else 2)

cells = {}
for r in ev:
    cells.setdefault(cell(r), []).append(r)
picked = []
for k in sorted(cells):
    pool = cells[k][:]; random.shuffle(pool)
    syms = set(); take = []
    for r in pool:                      # 銘柄が偏らないように
        if r['symbol'] in syms and len(take) < len(pool) - 1:
            continue
        take.append(r); syms.add(r['symbol'])
        if len(take) == 7:
            break
    picked += take
picked = picked[:80]
random.shuffle(picked)

bars_cache = {}
def bars_of(sym):
    if sym not in bars_cache:
        bars_cache[sym] = load(ROOT / 'data/ohlcv-1h-oanda' / f'{sym}.json')
    return bars_cache[sym]

def r6(x):
    return float(f'{x:.6g}')

def make_chart(r):
    bars = bars_of(r['symbol'])
    tb = int(dt.datetime.strptime(r['time_utc'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.timezone.utc).timestamp())
    i = next(k for k, b in enumerate(bars) if b['t'] == tb)      # ブレイク足
    w = bars[max(0, i - N_BARS):i]                               # ブレイク直前の足まで
    dur = int(r['duration'])
    # 4h足（判定時点で確定しているもの）
    last_t = w[-1]['t'] + 3600
    h4 = {}
    for b in bars[max(0, i - 400):i]:
        k = b['t'] // 14400
        if (k + 1) * 14400 > last_t:
            continue
        x = h4.setdefault(k, [b['o'], b['h'], b['l'], b['c']])
        x[1] = max(x[1], b['h']); x[2] = min(x[2], b['l']); x[3] = b['c']
    h4 = [h4[k] for k in sorted(h4)][-N_4H:]
    lab = []
    for b in w:
        d = dt.datetime.fromtimestamp(b['t'], NY)
        lab.append(d.strftime('%a %H'))
    return dict(
        o=[r6(b['o']) for b in w], h=[r6(b['h']) for b in w], l=[r6(b['l']) for b in w], c=[r6(b['c']) for b in w],
        lab=lab, box=dict(start=len(w) - dur, top=r6(float(r['box_top'])), bot=r6(float(r['box_bot']))),
        h4=[[r6(v) for v in x] for x in h4],
        next_hour=dt.datetime.fromtimestamp(tb, NY).strftime('%a %H:00'),
    )

cands = []
for k, r in enumerate(picked, 1):
    cands.append(dict(cid=f'c{k:02d}', sym=r['symbol'], row=r, chart=make_chart(r)))

# 一対比較: 反応回数か形成時間が異なる組を20組
pairs = []
pool = cands[:]
tries = 0
while len(pairs) < 20 and tries < 5000:
    tries += 1
    a, b = random.sample(pool, 2)
    if cell(a['row']) == cell(b['row']):
        continue
    key = tuple(sorted((a['cid'], b['cid'])))
    if key in {tuple(sorted(p)) for p in pairs}:
        continue
    pairs.append((a['cid'], b['cid']))

# 並び: 候補80を先に（ただし30問目以降に一対比較を混ぜる）、再出題10は元の出題から30問以上あとに
order = [('cand', c['cid']) for c in cands]
for n, p in enumerate(pairs):
    pos = 30 + n * 3 + n
    order.insert(min(pos, len(order)), ('pair', p))
reps = random.sample([c['cid'] for c in cands[:45]], 10)
for cid in reps:
    orig = next(k for k, o in enumerate(order) if o == ('cand', cid))
    pos = random.randint(max(orig + 30, len(order) - 25), len(order))
    order.insert(pos, ('rep', cid))

items, key_rows = [], []
for n, (typ, ref) in enumerate(order, 1):
    qid = f'q{n:03d}'
    if typ == 'pair':
        items.append(dict(id=qid, type='pair', a=ref[0], b=ref[1]))
        key_rows.append(dict(qid=qid, type='pair', ref=f'{ref[0]}|{ref[1]}'))
    else:
        items.append(dict(id=qid, type=typ, c=ref))
        key_rows.append(dict(qid=qid, type=typ, ref=ref))

public = dict(
    version=2,
    cands={c['cid']: dict(sym=c['sym'], **c['chart']) for c in cands},
    items=items,
)
out = Path(__file__).parent
json.dump(public, open(out / 'items_public.json', 'w'), separators=(',', ':'), ensure_ascii=False)
with open(out / 'items_key.csv', 'w', newline='') as fh:
    cols = ['cid', 'symbol', 'time_utc', 'dir', 'split', 'box_top', 'box_bot', 'height_atr', 'duration',
            'touches_broken', 'touches_other', 'touches_total', 'Y1_hit1R', 'R_tp1', 'Y2_hit2R', 'R_tp2']
    w = csv.DictWriter(fh, fieldnames=cols); w.writeheader()
    for c in cands:
        w.writerow({'cid': c['cid'], **{k: c['row'][k] for k in cols if k != 'cid'}})
with open(out / 'items_order.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=['qid', 'type', 'ref']); w.writeheader(); w.writerows(key_rows)
from collections import Counter
print('items', len(items), Counter(i['type'] for i in items), 'cands', len(cands),
      'size KB', round((out / 'items_public.json').stat().st_size / 1024))
print('cells', Counter(cell(c['row']) for c in cands))
