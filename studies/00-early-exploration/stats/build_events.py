"""事象テーブル events.csv を作る（studies/00-early-exploration/design/aoi-definition.md・studies/00-early-exploration/design/strategy-rules.md の式どおり）。

使い方: python3 studies/00-early-exploration/stats/build_events.py [--data data/ohlcv-1h-oanda] [--out studies/00-early-exploration/stats/events.csv]

- 線はスイング高安値（左右 PIVOT_K 本）から作り、近い価格の新しいスイングは既存の線にまとめる（オンライン・クラスタ）。
- 各線の接近・反発・尊重を1本ずつ追跡し、実体ブレイクした足 b で、判定時点 t=b-1 までの情報だけから特徴量を計算する。
- サポートは価格を反転（-l, -h）して同じ処理を行う。
- 結果（Y）は b+1 以降の足だけで計算する。特徴量と結果の間に先読みはない。
"""
import argparse, json, math, statistics as st, datetime as dt
from pathlib import Path
from collections import defaultdict

# ---- パラメータ（探索期間でのみ変更する。変更したら prereg.md に記録） ----
PIVOT_K = 3
CLUSTER_TOL = 0.25     # ATR倍。既存の線にまとめる距離
APPROACH = 0.15        # ATR倍。接近
BREAK_EXT = 0.10       # ATR倍。実体ブレイク
THETA = 0.75           # ATR倍。反発
MAG_BARS = 24          # 反発の大きさを測る本数
LIQ_RATIO = 0.3        # 相対出来高がこれ未満なら流動性除外
GAP_ATR = 0.5          # 窓の判定
EDGE_BARS = 48
DWELL_BARS = 48
LINE_EXPIRE = 500      # 最後の反発（または作成）からこの本数で線を捨てる
HORIZON = 48           # 結果の時間切れ
SL_EXTRA_ATR = 0.05    # SL = ブレイク足の安値 - (スプレッド + 0.05ATR)
TP_EPS_ATR = 0.10      # TP = 次のAOI - 0.1ATR
ENTRY_D = 0.25         # 指値エントリー: ブレイク足の終値からブレイク足の幅 × d だけ戻った価格
RELVOL_DAYS = 20

# 概算スプレッド（価格単位）。OANDAの一般的な水準の概算。
SPREAD = dict(AUDJPY=0.02, AUDUSD=0.00014, BTCUSD=50.0, EURAUD=0.00025, GBPAUD=0.0003,
              GBPJPY=0.03, JP225USD=8.0, NAS100USD=1.5, NZDUSD=0.00018, SPX500USD=0.5,
              US30USD=2.5, USDCHF=0.00018, USDJPY=0.015, XAUUSD=0.35)
ASSET = dict(AUDJPY='FX', AUDUSD='FX', EURAUD='FX', GBPAUD='FX', GBPJPY='FX', NZDUSD='FX',
             USDCHF='FX', USDJPY='FX', JP225USD='INDEX', NAS100USD='INDEX', SPX500USD='INDEX',
             US30USD='INDEX', XAUUSD='METAL_BTC', BTCUSD='METAL_BTC')

# 期間の分割（2026-10-28 決定案。prereg.md に記録する）
D = lambda s: int(dt.datetime.fromisoformat(s).replace(tzinfo=dt.timezone.utc).timestamp())
CONFIRM_START, CONFIRM_END = D('2026-05-01'), D('2026-08-28')   # 確認期間（封印）
PURGE_BEFORE = D('2026-04-27')     # 探索の終わりの3日は除外（結果が確認期間にかかる）
EMBARGO_END = D('2026-09-01')      # 確認の後の3日は除外


def split_of(t):
    if PURGE_BEFORE <= t < CONFIRM_START or CONFIRM_END <= t < EMBARGO_END:
        return 'purged'
    if CONFIRM_START <= t < CONFIRM_END:
        return 'confirm'
    return 'explore'


def load(path):
    b = json.load(open(path))['bars']
    return [dict(t=b['t'][i], o=b['o'][i], h=b['h'][i], l=b['l'][i], c=b['c'][i], v=b['v'][i])
            for i in range(len(b['t']))]


def atr_series(bars, n=14):
    out = [None] * len(bars)
    trs = []
    for i in range(1, len(bars)):
        p, b = bars[i - 1], bars[i]
        trs.append(max(b['h'] - b['l'], abs(b['h'] - p['c']), abs(b['l'] - p['c'])))
        if len(trs) >= n:
            out[i] = sum(trs[-n:]) / n
    return out


def relvol_series(bars):
    """同じUTC時刻の過去 RELVOL_DAYS 回の中央値に対する比（当該足は含めない）。"""
    hist = defaultdict(list)
    out = [None] * len(bars)
    for i, b in enumerate(bars):
        h = dt.datetime.fromtimestamp(b['t'], dt.timezone.utc).hour
        past = hist[h][-RELVOL_DAYS:]
        if len(past) >= 5:
            med = st.median(past)
            out[i] = b['v'] / med if med > 0 else None
        hist[h].append(b['v'])
    return out


def excluded_series(bars, atr, rv):
    ex = [False] * len(bars)
    for i in range(1, len(bars)):
        a = atr[i - 1]
        gap = bars[i]['t'] - bars[i - 1]['t'] > 3600 or (a and abs(bars[i]['o'] - bars[i - 1]['c']) > GAP_ATR * a)
        thin = rv[i] is not None and rv[i] < LIQ_RATIO
        if gap or thin:
            ex[i] = True
            if i + 1 < len(bars):
                ex[i + 1] = True
    return ex


def flip(bars):
    return [dict(t=b['t'], o=-b['o'], h=-b['l'], l=-b['h'], c=-b['c'], v=b['v']) for b in bars]


# ---------------- 上位足（4h・日・週）の文脈 ----------------
def htf_context(bars):
    """各1h足 i について、その足の確定時点で使える 4h・前日・前週の情報を返す。"""
    n = len(bars)
    buckets = []  # 4h足 [start_t, o, h, l, c]
    idx4 = []
    for b in bars:
        k = b['t'] // 14400
        if not buckets or buckets[-1][0] != k:
            buckets.append([k, b['o'], b['h'], b['l'], b['c']])
        else:
            x = buckets[-1]; x[2] = max(x[2], b['h']); x[3] = min(x[3], b['l']); x[4] = b['c']
        idx4.append(len(buckets) - 1)
    # 4h EMA50
    ema = []
    for j, x in enumerate(buckets):
        ema.append(x[4] if j == 0 else ema[-1] + (x[4] - ema[-1]) * 2 / 51)
    # 1h足 i の確定時点で確定している最後の4h足
    last4 = []
    for i, b in enumerate(bars):
        j = idx4[i]
        done = (b['t'] + 3600) % 14400 == 0
        last4.append(j if done else j - 1)
    # 4hスイング（左右3本）: 確定した4h足 j+3 が確定した時点で使える
    piv4 = []  # (confirm_j, price, type)
    for j in range(3, len(buckets) - 3):
        w = buckets[j - 3:j + 4]
        if buckets[j][2] == max(x[2] for x in w):
            piv4.append((j + 3, buckets[j][2]))
        if buckets[j][3] == min(x[3] for x in w):
            piv4.append((j + 3, buckets[j][3]))
    piv4.sort()
    # 前日・前週の高安値
    day_hl, week_hl = {}, {}
    for b in bars:
        d = dt.datetime.fromtimestamp(b['t'], dt.timezone.utc)
        dk, wk = d.date(), d.isocalendar()[:2]
        for dic, k in ((day_hl, dk), (week_hl, wk)):
            if k in dic:
                dic[k] = (max(dic[k][0], b['h']), min(dic[k][1], b['l']))
            else:
                dic[k] = (b['h'], b['l'])
    days, weeks = sorted(day_hl), sorted(week_hl)
    return dict(buckets=buckets, ema=ema, last4=last4, piv4=piv4,
                day_hl=day_hl, week_hl=week_hl, days=days, weeks=weeks)


def htf_levels(ctx, bar, i, lookback4=60):
    j = ctx['last4'][i]
    lv = [p for (cj, p) in ctx['piv4'] if cj <= j and cj > j - lookback4]
    d = dt.datetime.fromtimestamp(bar['t'], dt.timezone.utc)
    pd_ = [k for k in ctx['days'] if k < d.date()]
    if pd_:
        lv += list(ctx['day_hl'][pd_[-1]])
    pw = [k for k in ctx['weeks'] if k < d.isocalendar()[:2]]
    if pw:
        lv += list(ctx['week_hl'][pw[-1]])
    return lv


def trend_align(ctx, i, sign):
    j = ctx['last4'][i]
    if j < 6:
        return None
    slope = ctx['ema'][j] - ctx['ema'][j - 5]
    return int(slope * sign > 0)


# ---------------- 線の追跡 ----------------
class Line:
    __slots__ = ('L', 'created', 'eps', 'state', 'appr', 'resp', 'last_act')

    def __init__(self, L, created):
        self.L = L; self.created = created
        self.eps = []        # 反発のエピソード: dict(start, origin, oh, react)
        self.state = 'away'
        self.appr = 0; self.resp = 0
        self.last_act = created

    def update(self, i, b, atr_i, excluded):
        if excluded or atr_i is None:
            return
        near = b['h'] >= self.L - APPROACH * atr_i
        if near:
            self.appr += 1
            if b['c'] <= self.L:
                self.resp += 1
        if self.state == 'away' and near:
            self.eps.append(dict(start=i, origin=i, oh=b['h'], react=None))
            self.state = 'near'
        elif self.state == 'near':
            e = self.eps[-1]
            if b['h'] > e['oh']:
                e['oh'] = b['h']; e['origin'] = i
        if self.state == 'near' and b['l'] <= self.L - THETA * atr_i:
            self.eps[-1]['react'] = i
            self.state = 'away'
            self.last_act = i

    def reacted(self):
        return [e for e in self.eps if e['react'] is not None]


def process_side(sym, bars, atr, rv, ex, ctx, sign):
    """sign=+1: レジスタンスの上抜け（ロング）、-1: サポートの下抜け（ショート、bars は反転済み）。"""
    n = len(bars)
    lines, events = [], []
    for i in range(n):
        b, a_prev = bars[i], atr[i - 1] if i > 0 else None
        # 1) ブレイク判定（線の状態は i-1 まで）
        if a_prev:
            broken = [ln for ln in lines if b['c'] > ln.L + BREAK_EXT * a_prev]
            for ln in broken:
                lines.remove(ln)
            cands = [ln for ln in broken if len(ln.reacted()) >= 2]
            if cands:
                ln = max(cands, key=lambda x: x.L)   # 同じ足で複数抜けたら、最も上の線（直前の障害）を採る
                ev = make_event(sym, bars, atr, rv, ctx, sign, i, ln, lines)
                if ev:
                    events.append(ev)
        # 2) 線の更新
        for ln in lines:
            ln.update(i, b, atr[i], ex[i])
        lines = [ln for ln in lines if i - ln.last_act <= LINE_EXPIRE]
        # 3) 新しいスイング高値（i で確定）
        p = i - PIVOT_K
        if p >= PIVOT_K and atr[i]:
            w = bars[p - PIVOT_K:i + 1]
            if bars[p]['h'] == max(x['h'] for x in w) and not ex[p]:
                L = bars[p]['h']
                if not any(abs(ln.L - L) <= CLUSTER_TOL * atr[i] for ln in lines):
                    ln = Line(L, p)
                    for q in range(p, i + 1):
                        ln.update(q, bars[q], atr[q], ex[q])
                    lines.append(ln)
    return events


def make_event(sym, bars, atr, rv, ctx, sign, bi, ln, active):
    t = bi - 1
    A = atr[t]
    if not A or bi + 1 >= len(bars):
        return None
    L = ln.L
    eps = ln.reacted()
    nr = len(eps)
    # 反発の大きさ（判定時点 t までの足だけで測る）
    mags = []
    for e in eps:
        a0 = atr[e['start']] or A
        lo = min(bars[q]['l'] for q in range(e['start'], min(e['start'] + MAG_BARS, t) + 1))
        mags.append((L - lo) / a0)
    origins = [e['origin'] for e in eps]
    rvs = [math.log(rv[o]) for o in origins if rv[o] and rv[o] > 0]
    oh = [bars[o]['h'] for o in origins]
    # 反発ごとの谷（反発した足から次のエピソード開始まで、最後は t まで）
    troughs = []
    for k, e in enumerate(eps):
        nxt = None
        later = [x['start'] for x in ln.eps if x['start'] > e['react']]
        end = (later[0] - 1) if later else t
        end = min(end, t)
        seg = range(e['react'], end + 1)
        if len(seg):
            q = min(seg, key=lambda q: bars[q]['l'])
            troughs.append((q, bars[q]['l']))
    win = bars[max(0, t - EDGE_BARS + 1):t + 1]
    hh = max(x['h'] for x in win)
    dwin = bars[max(0, t - DWELL_BARS + 1):t + 1]
    f = dict(
        a1_n_react=math.log1p(nr),
        a2_react_mag=st.median(mags),
        a3_respect_rate=ln.resp / ln.appr if ln.appr else None,
        a4_react_vol=sum(rvs) / len(rvs) if rvs else None,
        a5_edge_dist=abs(hh - L) / A,
        a6_establish=math.log1p(eps[-1]['origin'] - eps[0]['origin']),
        a7_recency=math.log1p(t - eps[-1]['origin']),
        a8_equality=st.pstdev(oh) / A,
        a9_dwell=sum(1 for x in dwin if L - A <= x['c'] <= L),
        has3=int(nr >= 3),
    )
    # 上位足の水準（価格の向きを戻して比較する）
    real_L = L * sign
    lv = htf_levels(ctx, bars[t], t)
    f['a10_htf'] = int(any(abs(p - real_L) <= 0.3 * A for p in lv))
    if nr >= 3:
        half = nr // 2
        early, late = mags[:half], mags[-half:]
        f['a11_react_shrink'] = (sum(late) / len(late)) / (sum(early) / len(early)) if sum(early) > 0 else None
        tr = troughs[-3:]
        xs = [q for q, _ in tr]; ys = [y for _, y in tr]
        mx, my = sum(xs) / 3, sum(ys) / 3
        den = sum((x - mx) ** 2 for x in xs)
        f['a12_approach_slope'] = (sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / den) / A if den else None
        iv = [b2 - b1 for b1, b2 in zip(origins, origins[1:])]
        f['a13_interval_shrink'] = iv[-1] / st.median(iv[:-1]) if st.median(iv[:-1]) > 0 else None
    else:
        f['a11_react_shrink'] = f['a12_approach_slope'] = f['a13_interval_shrink'] = None

    # ブレイク足
    bb = bars[bi]
    spread = SPREAD.get(sym, 0)
    SL = bb['l'] - (spread + SL_EXTRA_ATR * A)
    E0 = bb['c']
    R0 = E0 - SL
    if R0 <= 0:
        return None
    rng = bb['h'] - bb['l']
    f.update(
        b1_risk_atr=R0 / A,
        b2_body_ratio=abs(bb['c'] - bb['o']) / rng if rng > 0 else 0,
        b3_close_ext=(bb['c'] - L) / A,
        b4_brk_vol=math.log(rv[bi]) if rv[bi] and rv[bi] > 0 else None,
        b5_gap=int(bb['t'] - bars[bi - 1]['t'] > 3600 or abs(bb['o'] - bars[bi - 1]['c']) > GAP_ATR * A),
    )
    # 文脈
    nxt = [x.L for x in active if x.L > E0 and len(x.reacted()) >= 2]
    next_aoi = min(nxt) if nxt else None
    f['x1_trend_align'] = trend_align(ctx, t, sign)
    f['x2_room_R'] = min((next_aoi - E0) / R0, 5.0) if next_aoi else 5.0
    hr = dt.datetime.fromtimestamp(bars[bi + 1]['t'], dt.timezone.utc).hour
    f['x3_session'] = 'tokyo' if hr < 7 else 'london' if hr < 13 else 'ny' if hr < 21 else 'late'
    hist = [x for x in atr[max(0, t - 60 * 24):t + 1] if x]
    f['x4_atr_pct'] = sum(1 for x in hist if x <= A) / len(hist)

    # ---- 結果（b+1 以降のみ）----
    fut = bars[bi + 1:bi + 1 + HORIZON]

    def first_touch(E, target, start=0):
        """SLより先に target に届けば1。同じ足で両方なら0（保守的）。時間切れは0。"""
        for k, x in enumerate(fut[start:]):
            if x['l'] <= SL:
                return 0
            if x['h'] >= target:
                return 1
        return 0

    def mfe(E, R):
        best = 0
        for x in fut:
            if x['l'] <= SL:
                break
            best = max(best, (x['h'] - E) / R)
        return min(best, 3.0)

    f['Y1_hit1R'] = first_touch(E0, E0 + R0)
    f['Y2_hit2R'] = first_touch(E0, E0 + 2 * R0)
    f['Y3_mfe_R'] = mfe(E0, R0)

    def trade(E, R, fill_bar_low_check):
        if next_aoi is None:
            room = 99
        else:
            room = (next_aoi - TP_EPS_ATR * A - E) / R
        tp = E + (1 if room < 1 else 2 if room > 2 else room) * R
        cost = spread / R
        for k, x in enumerate(fut):
            if x['l'] <= SL:
                return -1 - cost
            if k == 0 and fill_bar_low_check:
                continue   # 指値の足: 戻りの後にTPに届いたかは1hでは分からないので数えない
            if x['h'] >= tp:
                return (tp - E) / R - cost
        return (fut[-1]['c'] - E) / R - cost if fut else 0

    f['Y4_trade_R_open'] = trade(E0, R0, False)
    E1 = bb['c'] - ENTRY_D * rng
    filled = E1 > SL and fut[0]['l'] <= E1
    f['limit_filled'] = int(filled)
    f['Y4_trade_R_limit'] = trade(E1, E1 - SL, True) if filled else None

    t_b = bars[bi]['t']
    return dict(symbol=sym, asset_class=ASSET.get(sym, '?'),
                time_utc=dt.datetime.fromtimestamp(t_b, dt.timezone.utc).strftime('%Y-%m-%d %H:%M'),
                date=dt.datetime.fromtimestamp(t_b, dt.timezone.utc).strftime('%Y-%m-%d'),
                dir='long' if sign > 0 else 'short', level=real_L, atr=A, split=split_of(t_b), **f)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data/ohlcv-1h-oanda')
    ap.add_argument('--out', default='studies/00-early-exploration/stats/events.csv')
    args = ap.parse_args()
    rows = []
    for p in sorted(Path(args.data).glob('*.json')):
        sym = p.stem
        bars = load(p)
        atr = atr_series(bars)
        rv = relvol_series(bars)
        ex = excluded_series(bars, atr, rv)
        ctx = htf_context(bars)
        up = process_side(sym, bars, atr, rv, ex, ctx, +1)
        fb = flip(bars)
        # 反転足のATRは同じ。4h文脈は元の足のものを使い、符号で向きを合わせる
        dn = process_side(sym, fb, atr, rv, ex, ctx, -1)
        rows += up + dn
        print(f'{sym:10s} long {len(up):5d}  short {len(dn):5d}')
    keys = list(rows[0].keys())
    for r in rows:
        for k in r:
            if k not in keys:
                keys.append(k)
    import csv
    with open(args.out, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    print('total', len(rows), Counter(r['split'] for r in rows))


if __name__ == '__main__':
    main()
