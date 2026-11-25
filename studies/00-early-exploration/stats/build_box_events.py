"""箱（レンジ）の実体ブレイク事象を作る。2要素モデル（反応回数・形成時間）用。定義は studies/00-early-exploration/design/box-model.md。

使い方: python3 studies/00-early-exploration/stats/build_box_events.py [--data data/ohlcv-1h-oanda] [--out studies/00-early-exploration/stats/box_events.csv]
         python3 studies/00-early-exploration/stats/build_box_events.py --baseline   # ランダムな足の基準（studies/00-early-exploration/stats/box_baseline.csv）も作る
"""
import argparse, csv, math, sys, datetime as dt
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from build_events import load, atr_series, SPREAD, ASSET, split_of

# ---- 箱の定義（2026-10-28 結果を見る前に固定）----
ATR_LONG = 100     # 箱の高さの基準にするATRの本数（箱の中で縮むATRに引きずられないよう長めにする）
H_MAX = 2.0        # 箱の高さの上限（ATR_LONG倍）
N_MIN = 8          # 形成時間の下限（本）
N_MAX = 240        # 形成時間の上限（本）
TOUCH_ZONE = 0.20  # 境界から箱の高さ×0.2以内に届いたら「接触」
BREAK_EXT = 0.10   # ATR倍。実体ブレイク（終値が境界を越える幅）
MIN_TOUCH = 2      # 抜けた側の反応回数の下限
HORIZON = 48
SL_EXTRA_ATR = 0.05


def box_at(bars, end, atr_l, start_min):
    """end（含む）で終わる最も長い箱。条件: 高さ <= H_MAX×ATR、N_MIN本以上、start_min 以降から始まる。"""
    A = atr_l[end]
    if not A:
        return None
    hi, lo, best = -math.inf, math.inf, None
    for s in range(end, max(start_min, end - N_MAX + 1) - 1, -1):
        hi = max(hi, bars[s]['h']); lo = min(lo, bars[s]['l'])
        if hi - lo > H_MAX * A:
            break
        if end - s + 1 >= N_MIN:
            best = (s, hi, lo)
    return best


def touches(bars, s, e, level, side, height):
    """境界への反応回数: 接触ゾーンに入ってから、箱の中央を越えて離れたら1回と数える。
    最後の接触が離れる前にブレイクした場合、その接触は数えない（反応になっていない）。"""
    mid = level - height / 2 if side == 'top' else level + height / 2
    zone = TOUCH_ZONE * height
    n, inside = 0, False
    for q in range(s, e + 1):
        b = bars[q]
        hit = b['h'] >= level - zone if side == 'top' else b['l'] <= level + zone
        away = b['l'] <= mid if side == 'top' else b['h'] >= mid
        if not inside and hit:
            inside = True
        if inside and away:   # 接触のあと中央まで離れた（同じ足の長いヒゲも含む）→ 反応1回
            n += 1; inside = False
    return n


def outcome(fut, E, SL, R, tp_mult, spread):
    """SLより先に E + tp_mult×R に届いたか（同じ足で両方なら負け）、と損益R（コスト込み・時間切れは終値）。"""
    tp = E + tp_mult * R
    for x in fut:
        if x['l'] <= SL:
            return 0, -1 - spread / R
        if x['h'] >= tp:
            return 1, tp_mult - spread / R
    return 0, ((fut[-1]['c'] - E) / R - spread / R) if fut else 0


def flipbar(b):
    return dict(t=b['t'], o=-b['o'], h=-b['l'], l=-b['h'], c=-b['c'], v=b['v'])


def event_row(sym, bars, i, sign, s, top, bot, A, n_top, n_bot):
    bb = bars[i]
    spread = SPREAD.get(sym, 0)
    fut = bars[i + 1:i + 1 + HORIZON]
    if sign < 0:
        bb = flipbar(bb); fut = [flipbar(x) for x in fut]
    SL = bb['l'] - (spread + SL_EXTRA_ATR * A)
    E = bb['c']
    R = E - SL
    y1, r1 = outcome(fut, E, SL, R, 1, spread)
    y2, r2 = outcome(fut, E, SL, R, 2, spread)
    t = bars[i]['t']
    hr = dt.datetime.fromtimestamp(bars[i]['t'], dt.timezone.utc).hour
    return dict(
        symbol=sym, asset_class=ASSET.get(sym, '?'),
        time_utc=dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d %H:%M'),
        date=dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d'),
        dir='long' if sign > 0 else 'short', split=split_of(t),
        box_top=top, box_bot=bot, atr=A, height_atr=(top - bot) / A,
        duration=i - s,                                  # 形成時間（本）: 箱の開始からブレイク直前の足まで
        touches_broken=n_top if sign > 0 else n_bot,     # 抜けた側の反応回数（主）
        touches_other=n_bot if sign > 0 else n_top,
        touches_total=n_top + n_bot,
        risk_atr=R / A, hour_utc=hr,
        Y1_hit1R=y1, R_tp1=r1, Y2_hit2R=y2, R_tp2=r2,
    )


def build(sym, bars):
    atr_l = atr_series(bars, ATR_LONG)
    rows, last_event = [], -1
    for i in range(1, len(bars) - 1):
        box = box_at(bars, i - 1, atr_l, last_event + 1)
        if not box:
            continue
        s, top, bot = box
        A = atr_l[i - 1]
        c = bars[i]['c']
        sign = 1 if c > top + BREAK_EXT * A else -1 if c < bot - BREAK_EXT * A else 0
        if not sign:
            continue
        h = top - bot
        n_top = touches(bars, s, i - 1, top, 'top', h)
        n_bot = touches(bars, s, i - 1, bot, 'bot', h)
        if (n_top if sign > 0 else n_bot) < MIN_TOUCH:
            continue
        rows.append(event_row(sym, bars, i, sign, s, top, bot, A, n_top, n_bot))
        last_event = i
    return rows


def baseline(sym, bars):
    """ランダムな足の基準: 各足の終値で、その足の安値（売りは高値）をSLにして入ったと仮定したときの結果。"""
    atr_l = atr_series(bars, ATR_LONG)
    out = []
    for i in range(ATR_LONG + 1, len(bars) - 1):
        A = atr_l[i - 1]
        for sign in (1, -1):
            bb = bars[i] if sign > 0 else flipbar(bars[i])
            fut = bars[i + 1:i + 1 + HORIZON]
            if sign < 0:
                fut = [flipbar(x) for x in fut]
            spread = SPREAD.get(sym, 0)
            SL = bb['l'] - (spread + SL_EXTRA_ATR * A)
            R = bb['c'] - SL
            if R <= 0:
                continue
            y1, r1 = outcome(fut, bb['c'], SL, R, 1, spread)
            t = bars[i]['t']
            out.append(dict(symbol=sym, date=dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%d'),
                            dir='long' if sign > 0 else 'short', split=split_of(t), risk_atr=R / A,
                            Y1_hit1R=y1, R_tp1=r1))
    return out


def write(rows, path):
    with open(path, 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', default='data/ohlcv-1h-oanda')
    ap.add_argument('--out', default='studies/00-early-exploration/stats/box_events.csv')
    ap.add_argument('--baseline', action='store_true')
    a = ap.parse_args()
    rows, base = [], []
    for p in sorted(Path(a.data).glob('*.json')):
        bars = load(p)
        r = build(p.stem, bars)
        rows += r
        if a.baseline:
            base += baseline(p.stem, bars)
        print(f'{p.stem:10s} {len(r):4d}')
    write(rows, a.out)
    from collections import Counter
    print('total', len(rows), Counter(r['split'] for r in rows))
    if a.baseline:
        write(base, 'studies/00-early-exploration/stats/box_baseline.csv')
        print('baseline', len(base))


if __name__ == '__main__':
    main()
