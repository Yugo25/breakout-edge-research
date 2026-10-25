"""1h足からAOI(注文が溜まっていそうな水平線)を検出し、ユーザーのAOIと照合する。

使い方: python3 aoi_detect.py <ohlcvのjsonがあるディレクトリ> [--charts]
  ohlcv/<SYMBOL>.json は TradingView get-ohlcv(format=columns) の出力そのまま。
"""
import csv, json, sys, datetime as dt
from pathlib import Path

HERE = Path(__file__).parent

# ---- パラメータ ----
LOOKBACK = 240      # 検出に使う過去の1h足本数(約2週間)
PIVOT_K = 3         # スイング判定の左右本数
CLUSTER_TOL = 0.25  # クラスタ幅(ATR倍)
RECENT = 72         # 「直近」とみなす本数(約3営業日)
EDGE_BARS = 24      # レンジ端判定に使う直近本数
NEAR_ATR = 3        # 現在値から何ATR以内の線を候補とするか
MATCH_TOL = 0.30    # ユーザーAOIと一致とみなす距離(ATR倍)
EXCLUDE = {'1'}     # データ不一致(Spreadexは週末も足があるがOANDAには無い)


def load(data, sym):
    b = json.load(open(data / f'{sym}.json'))['bars']
    return [dict(t=b['t'][i], o=b['o'][i], h=b['h'][i], l=b['l'][i], c=b['c'][i])
            for i in range(len(b['t']))]


def atr(bars, n=14):
    tr = [max(b['h'] - b['l'], abs(b['h'] - p['c']), abs(b['l'] - p['c']))
          for p, b in zip(bars, bars[1:])]
    return sum(tr[-n:]) / n


def top(b):
    return max(b['o'], b['c'])


def bot(b):
    return min(b['o'], b['c'])


def pivots(bars, k):
    """スイング高値・安値。ヒゲ先と実体端の両方を候補にする。"""
    out = []
    for i in range(k, len(bars) - k):
        win = bars[i - k:i + k + 1]
        if bars[i]['h'] == max(x['h'] for x in win):
            out += [(i, bars[i]['h']), (i, top(bars[i]))]
        if bars[i]['l'] == min(x['l'] for x in win):
            out += [(i, bars[i]['l']), (i, bot(bars[i]))]
    return out


def features(bars, lvl, tol, idx):
    n = len(bars)
    recent = bars[-RECENT:]
    edge_win = bars[-EDGE_BARS:]
    hi, lo = max(b['h'] for b in edge_win), min(b['l'] for b in edge_win)
    return dict(
        touches=len(set(idx)),                                   # 反応回数(全期間)
        touches_recent=len({i for i in idx if i >= n - RECENT}),  # 直近の反応回数
        cross_recent=sum(1 for b in recent                       # 直近で実体が線をまたいだ本数
                         if bot(b) < lvl - tol and top(b) > lvl + tol),
        edge=int(abs(lvl - hi) <= 2 * tol or abs(lvl - lo) <= 2 * tol),  # 直近レンジの端か
        age=n - min(idx),
    )


def score(f):
    return f['touches_recent'] * 1.5 + f['touches'] * 0.5 + f['edge'] * 3 - f['cross_recent'] * 2


def detect(bars):
    """水平線候補をスコア順で返す。"""
    a = atr(bars)
    tol = CLUSTER_TOL * a
    piv = sorted(pivots(bars, PIVOT_K), key=lambda p: p[1])
    clusters, cur = [], [piv[0]]
    for p in piv[1:]:
        if p[1] - cur[0][1] <= 2 * tol:
            cur.append(p)
        else:
            clusters.append(cur)
            cur = [p]
    clusters.append(cur)
    levels = []
    for cl in clusters:
        idx = [p[0] for p in cl]
        if len(set(idx)) < 2:
            continue
        lvl = sorted(p[1] for p in cl)[len(cl) // 2]
        f = features(bars, lvl, tol, idx)
        levels.append(dict(level=lvl, score=round(score(f), 2), **f))
    return a, sorted(levels, key=lambda x: -x['score'])


def find_break(bars, aoi, d, entry_i):
    """エントリー前8本以内で、ユーザーAOIを実体(窓開けは前足終値)で越えて確定した足。"""
    for prev_close in (False, True):
        for i in range(entry_i, max(entry_i - 9, 0), -1):
            o = bars[i - 1]['c'] if prev_close else bars[i]['o']
            c = bars[i]['c']
            if (d == 'L' and o < aoi < c) or (d == 'S' and o > aoi > c):
                return i
    return None


def evaluate(data):
    rows = [r for r in csv.DictReader(open(HERE / 'ground_truth.csv')) if r['id'] not in EXCLUDE]
    out = []
    for r in rows:
        bars = load(data, r['symbol'])
        aoi, d = float(r['aoi']), r['dir']
        et = dt.datetime.fromisoformat(r['entry_utc']).replace(tzinfo=dt.UTC).timestamp()
        ei = max(i for i, b in enumerate(bars) if b['t'] < et)
        bi = find_break(bars, aoi, d, ei)
        hist = bars[bi - LOOKBACK:bi]          # ブレイク足より前だけを使う(先読みなし)
        a, levels = detect(hist)
        price = hist[-1]['c']
        near = [l for l in levels if abs(l['level'] - price) <= NEAR_ATR * a]
        # 評価A: 候補(現在値±3ATR)の中でユーザーAOIは何位か
        rank = next((k + 1 for k, l in enumerate(near) if abs(l['level'] - aoi) / a <= MATCH_TOL), None)
        # 評価B: ブレイク足が越えた線のうち最高スコアの線 = 「機械が選ぶAOI」
        lo_, hi_ = sorted((price, bars[bi]['c']))
        crossed = [l for l in levels if lo_ < l['level'] < hi_]
        pick = crossed[0] if crossed else None
        out.append(dict(r=r, bars=bars, bi=bi, a=a, near=near, rank=rank, pick=pick,
                        match=pick is not None and abs(pick['level'] - aoi) / a <= MATCH_TOL))
    return out


def chart(x, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    from matplotlib import font_manager
    for f in ('WenQuanYi Zen Hei', 'Unifont-JP'):
        if any(f in fe.name for fe in font_manager.fontManager.ttflist):
            plt.rcParams['font.family'] = f
            break
    r, bars, bi, a = x['r'], x['bars'], x['bi'], x['a']
    seg = bars[bi - 120:bi + 13]
    fig, ax = plt.subplots(figsize=(11, 5.5))
    for i, b in enumerate(seg):
        col = '#26a69a' if b['c'] >= b['o'] else '#333333'
        ax.vlines(i, b['l'], b['h'], color=col, lw=0.8)
        ax.add_patch(plt.Rectangle((i - 0.3, bot(b)), 0.6, max(top(b) - bot(b), a * 0.01), color=col))
    ax.axvline(119.5, color='#5b8def', lw=0.8, ls=':')
    for k, l in enumerate(x['near'][:5]):
        ax.axhline(l['level'], color='#e8710a', lw=2.2 - k * 0.35, alpha=0.9 - k * 0.12)
        ax.text(len(seg) + 0.5, l['level'], f"#{k + 1} {l['level']:g}", color='#e8710a', va='center', fontsize=8)
    ax.axhline(float(r['aoi']), color='#d93025', lw=1.2, ls='--')
    res = '一致' if x['match'] else '不一致'
    ax.set_title(f"#{r['id']} {r['symbol']} {r['dir']}  あなたのAOI {r['aoi']}(赤破線)  "
                 f"検出上位5本(橙)  あなたのAOIの順位: {x['rank'] or '圏外'}  ブレイク足: {res}", fontsize=10)
    ax.set_xlim(-1, len(seg) + 8)
    ax.set_xticks([])
    fig.tight_layout()
    fig.savefig(path, dpi=90)
    plt.close(fig)


def main():
    data = Path(sys.argv[1]) if len(sys.argv) > 1 and not sys.argv[1].startswith("--") else HERE.parent / "data" / "ohlcv-1h"
    res = evaluate(data)
    with open(HERE / 'results.csv', 'w') as f:
        w = csv.writer(f)
        w.writerow(['id', 'symbol', 'user_aoi', 'atr', 'rank_in_candidates', 'machine_pick', 'match',
                    'pick_touches', 'pick_touches_recent', 'pick_cross_recent', 'pick_edge'])
        for x in res:
            p = x['pick'] or {}
            w.writerow([x['r']['id'], x['r']['symbol'], x['r']['aoi'], round(x['a'], 5), x['rank'] or '',
                        p.get('level', ''), x['match'], p.get('touches', ''), p.get('touches_recent', ''),
                        p.get('cross_recent', ''), p.get('edge', '')])
    n = len(res)
    for k in (1, 3, 5):
        print(f'候補内で上位{k}位以内: {sum(1 for x in res if x["rank"] and x["rank"] <= k)}/{n}')
    print(f'候補内のどこか: {sum(1 for x in res if x["rank"])}/{n}')
    print(f'ブレイク足で機械が選んだ線 = あなたのAOI: {sum(x["match"] for x in res)}/{n}')
    if '--charts' in sys.argv:
        (HERE / 'charts').mkdir(exist_ok=True)
        for x in res:
            chart(x, HERE / 'charts' / f"{x['r']['id']:>03}_{x['r']['symbol']}.png")


if __name__ == '__main__':
    main()
