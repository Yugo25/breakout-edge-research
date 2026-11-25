"""判定ページの回答(labels/*.json)と正解キーを突き合わせて集計する。

回答は Claude が ArtifactData の list(out_dir指定)で labels/<qid>.json に保存してから実行する。
"""
import csv, json, statistics as st
from pathlib import Path

here = Path(__file__).parent
key = {r['qid']: r for r in csv.DictReader(open(here / 'items_key.csv'))}
ans = {p.stem: json.load(open(p)) for p in (here / 'answers' / 'labels').glob('*.json')}
ans = {k: (v.get('data', v)) for k, v in ans.items()}
yes = {'S', 'A', 'B'}
grade = {'S': 3, 'A': 2, 'B': 1, 'no': 0}
print(f'回答数 {len(ans)}/{len(key)}')
for s in ('high', 'mid', 'low', 'user_trade'):
    q = [k for k in key if key[k]['stratum'] == s and k in ans]
    v = [ans[k]['verdict'] for k in q]
    print(f'{s:10s} n={len(q):2d}  AOIと呼べる={sum(x in yes for x in v)}  違う={v.count("no")}  迷う={v.count("unsure")}  '
          f'近くの別の線={sum(1 for k in q if ans[k].get("nearby"))}')
pairs = [(float(key[k]['score']), grade[ans[k]['verdict']]) for k in ans if ans[k]['verdict'] in grade]
if len(pairs) > 2:
    print('スコアと等級の相関:', round(st.correlation(*zip(*pairs)), 2))
