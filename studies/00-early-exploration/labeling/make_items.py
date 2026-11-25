"""ブラインド判定用の出題(画像+一覧)を作る。

機械のブレイクシグナル(studies/00-early-exploration/aoi/machine_breaks.csv)をスコア上位・中位・下位から各18件、
あなたの実トレード6件を混ぜて計60件。順番はシャッフルし、正解キーは items_key.csv に分けて保存する。
"""
import csv, json, random, sys, datetime as dt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'aoi'))
import aoi_detect as m

DATA = ROOT / 'data' / 'ohlcv-1h'
OUT = Path(__file__).parent
SITE = OUT / 'site'
USER_TRADES = ['4', '7', '10', '12', '17', '21']   # 一致した実トレード(勝ち負け混在)
random.seed(20261025)

ev = list(csv.DictReader(open(ROOT / 'aoi' / 'machine_breaks.csv')))
ev = [e for e in ev if e['traded'] == 'False']
strata = {'high': [e for e in ev if float(e['score']) >= 8],
          'mid': [e for e in ev if 4 <= float(e['score']) < 8],
          'low': [e for e in ev if float(e['score']) < 4]}
items = []
for name, pool in strata.items():
    for e in random.sample(pool, 18):
        items.append(dict(stratum=name, symbol=e['symbol'], time_utc=e['time_utc'], dir=e['dir'],
                          level=float(e['level']), score=float(e['score'])))
gt = {x['r']['id']: x for x in m.evaluate(DATA)}
for tid in USER_TRADES:
    x = gt[tid]
    items.append(dict(stratum='user_trade', symbol=x['r']['symbol'],
                      time_utc=dt.datetime.fromtimestamp(x['bars'][x['bi']]['t'], dt.UTC).strftime('%Y-%m-%d %H:%M'),
                      dir=x['r']['dir'], level=x['pick']['level'], score=x['pick']['score'], trade_id=tid))
random.shuffle(items)


def render(it, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    bars = m.load(DATA, it['symbol'])
    t = dt.datetime.strptime(it['time_utc'], '%Y-%m-%d %H:%M').replace(tzinfo=dt.UTC).timestamp()
    bi = next(i for i, b in enumerate(bars) if b['t'] == t)
    seg = bars[bi - 100:bi + 1]                     # ブレイク足まで。未来は見せない
    fig, ax = plt.subplots(figsize=(8.4, 4.2), dpi=100)
    fig.patch.set_facecolor('#fbfaf7'); ax.set_facecolor('#fbfaf7')
    a = m.atr(bars[bi - 100:bi])
    for i, b in enumerate(seg):
        up = b['c'] >= b['o']
        col = '#1f9e89' if up else '#2b2b2b'
        ax.vlines(i, b['l'], b['h'], color=col, lw=0.8)
        ax.add_patch(plt.Rectangle((i - 0.32, min(b['o'], b['c'])), 0.64,
                                   max(abs(b['c'] - b['o']), a * 0.02), color=col))
    ax.axvspan(len(seg) - 1.5, len(seg) - 0.5, color='#4a7bd0', alpha=0.13, lw=0)
    ax.axhline(it['level'], color='#e0762b', lw=2.2)
    ax.set_xlim(-1, len(seg) + 1)
    ax.set_xticks([]); ax.tick_params(axis='y', labelsize=8, colors='#555')
    for s in ax.spines.values():
        s.set_visible(False)
    fig.tight_layout(pad=0.4)
    fig.savefig(path)
    plt.close(fig)


(SITE / 'img').mkdir(parents=True, exist_ok=True)
public = []
with open(OUT / 'items_key.csv', 'w') as f:
    w = csv.writer(f)
    w.writerow(['qid', 'stratum', 'symbol', 'time_utc', 'dir', 'level', 'score', 'trade_id'])
    for n, it in enumerate(items, 1):
        qid = f'q{n:02d}'
        render(it, SITE / 'img' / f'{qid}.png')
        w.writerow([qid, it['stratum'], it['symbol'], it['time_utc'], it['dir'], it['level'], it['score'], it.get('trade_id', '')])
        public.append(dict(id=qid, symbol=it['symbol'], dir=it['dir'], level=it['level']))
json.dump(public, open(OUT / 'items_public.json', 'w'), ensure_ascii=False)
print(len(public), 'items')
