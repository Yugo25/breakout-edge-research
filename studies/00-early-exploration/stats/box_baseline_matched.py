"""箱のブレイクを、リスク幅（ATR比）の分布をそろえたランダムな足と比べる（探索期間のみ）。"""
import pandas as pd, numpy as np
d = pd.read_csv('studies/00-early-exploration/stats/box_events.csv'); d = d[d.split == 'explore']
b = pd.read_csv('studies/00-early-exploration/stats/box_baseline.csv'); b = b[b.split == 'explore']
q = np.quantile(d.risk_atr, np.linspace(0, 1, 11)); q[0] = 0; q[-1] = np.inf
d['bin'] = pd.cut(d.risk_atr, q, labels=False, include_lowest=True)
b['bin'] = pd.cut(b.risk_atr, q, labels=False, include_lowest=True)
w = d.bin.value_counts(normalize=True)
bm = b.dropna(subset=['bin']).groupby('bin')[['Y1_hit1R', 'R_tp1']].mean()
print('ランダムな足（リスク幅を箱にそろえた）: Y1=%.3f  R_tp1=%.3f' % ((bm.Y1_hit1R * w).sum(), (bm.R_tp1 * w).sum()))
print('箱のブレイク                          : Y1=%.3f  R_tp1=%.3f' % (d.Y1_hit1R.mean(), d.R_tp1.mean()))
