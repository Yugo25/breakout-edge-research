"""AOI 検出 第8.4版の候補（v84.PARAMS_V84、未固定）の診断：成績の検証と、判断基準を磨くための材料集め（探索的な記述）。

これまでの検証（backtest_rr.py など）は「機械で拾ったブレイクに入ると勝てるか」だけを見た。ここでは同じ問いに加えて、
  1. 成績（backtest_rr.py と同じ規則）：RR 1:1・1:1.5、スプレッド別、年ごと、条件をそろえたランダムな足との差
  2. ブレイク後の値動きの経路：SL・TP の置き方と切り離した値動き（ATR 単位、スプレッドなし）
  3. 比較の相手を2つ：ランダムな足と、「直近12本の実体の高値を終値で更新しただけの足」（AOI の条件を外した足）
  4. 特徴量ごとの成果：AOI・ブレイク足・文脈（時間帯、上位の流れ、レンジの中の位置、直前の値動き）
  5. 売買の形（入り方・SL・TP）を変えたときの成績
  6. 特徴量を組み合わせた予測（学習に使っていない年で評価）
を、すべて探索期間だけで計算する（確認期間・保留期間は事前登録まで開けない）。

ここで見つかる差は、多数の切り口を試した中の差であり、仮説の材料にとどまる。検定は事前登録して確認期間で行う。

使い方: python3 studies/06-aoi-v8-detection/pipeline/diagnose_v84.py            （XAUUSD）
        python3 studies/06-aoi-v8-detection/pipeline/diagnose_v84.py EURUSD     （data/ohlcv-1h-dukascopy/EURUSD.json。ほかの銘柄の節は出さない）
出力:   studies/06-aoi-v8-detection/results/diagnose_v84/（XAUUSD）、studies/06-aoi-v8-detection/results/diagnose_v84_eurusd/（EURUSD）
"""
import datetime as dt
import json
import math
import random
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import v84  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))
from breakout.baseline import build_pool  # noqa: E402
from breakout.data import atr_series, load_bars  # noqa: E402
from breakout.features import atr_level, session_of, weekday_ny  # noqa: E402
from breakout.outcomes import hit_kr  # noqa: E402
from breakout.splits import split_of  # noqa: E402

# 銘柄ごとの設定：スプレッド（価格の単位。最初が0、MAIN が主）、表示の単位
SYMBOLS = {
    "XAUUSD": dict(spreads=(0.0, 0.25, 0.35, 0.50), main=0.35, unit="ドル", scale=1.0, tag=""),
    "EURUSD": dict(spreads=(0.0, 0.00005, 0.00008, 0.00012), main=0.00008, unit="pips", scale=1e4, tag="_eurusd"),
}
SYM = sys.argv[1].upper() if len(sys.argv) > 1 and sys.argv[1].upper() in SYMBOLS else "XAUUSD"
CFG = SYMBOLS[SYM]
WORK = ROOT / "work/aoi_v8"
OUT = ROOT / f"studies/06-aoi-v8-detection/results/diagnose_v84{CFG['tag']}"
WORK.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)

HORIZON = 24
SPREADS = CFG["spreads"]
MAIN_SPREAD = CFG["main"]


def px(v, nd=2):
    """価格の幅を、銘柄の表示の単位で書く（XAUUSD はドル、EURUSD は pips）。"""
    return f"{v * CFG['scale']:.{nd if CFG['scale'] == 1 else 1}f}{CFG['unit']}"

SL_EXTRA = 0.05
SEED = 20261110
B = 2000
K_RAND = 5
FORM_MIN = v84.PARAMS_V84["form_min"]

lines = []


def say(s=""):
    lines.append(s)
    print(s)


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def boot_ci(x, groups, rng, stat=np.mean, b=B):
    """日ごとにまとめて復元抽出した 95% 区間。"""
    x = np.asarray(x, float)
    codes = pd.factorize(np.asarray(groups))[0]
    idx_by = [np.flatnonzero(codes == g) for g in range(codes.max() + 1)]
    m = np.empty(b)
    for i in range(b):
        pick = rng.integers(0, len(idx_by), len(idx_by))
        m[i] = stat(x[np.concatenate([idx_by[j] for j in pick])])
    return np.percentile(m, [2.5, 97.5])


def boot_diff(x, gx, y, gy, rng, b=B):
    """2つの集団の平均の差（x − y）の 95% 区間。日ごとの復元抽出を、集団ごとに独立に行う。"""
    def draws(v, g):
        v = np.asarray(v, float)
        codes = pd.factorize(np.asarray(g))[0]
        idx_by = [np.flatnonzero(codes == k) for k in range(codes.max() + 1)]
        sums = np.array([v[i].sum() for i in idx_by])
        cnts = np.array([len(i) for i in idx_by])
        pick = rng.integers(0, len(idx_by), (b, len(idx_by)))
        return sums[pick].sum(1) / cnts[pick].sum(1)
    d = draws(x, gx) - draws(y, gy)
    return np.percentile(d, [2.5, 97.5])


# ───────────────────────── 値動きの配列（向きごとに上下をそろえる）
class Market:
    def __init__(self, bars):
        self.bars = bars
        self.n = len(bars)
        self.t = np.array([x["t"] for x in bars])
        self.o = np.array([x["o"] for x in bars], float)
        self.h = np.array([x["h"] for x in bars], float)
        self.l = np.array([x["l"] for x in bars], float)
        self.c = np.array([x["c"] for x in bars], float)
        self.v = np.array([x["v"] for x in bars], float)
        self.atr = atr_series(bars, 14)
        self.atr_np = np.array([a if a else np.nan for a in self.atr])
        c = pd.Series(self.c)
        self.ema200 = c.ewm(span=200, adjust=False).mean().to_numpy()
        self.ema50 = c.ewm(span=50, adjust=False).mean().to_numpy()
        self.split = [split_of(bars, i, HORIZON) for i in range(self.n)]
        dtm = pd.to_datetime(self.t, unit="s", utc=True)
        self.date = dtm.strftime("%Y-%m-%d").to_numpy()
        self.year = dtm.year.to_numpy()
        self.hour = dtm.hour.to_numpy()

    def al(self, d):
        """向き d にそろえた (高値, 安値, 終値, 始値)。売りは符号を反転する。"""
        if d == 1:
            return self.h, self.l, self.c, self.o
        return -self.l, -self.h, -self.c, -self.o


def path_measures(m, b, d, A):
    """ブレイク足の終値からの値動き（ATR 単位、スプレッドなし）。先読みは成果の側だけ。"""
    H, L_, C, _ = m.al(d)
    c0 = C[b]
    hi = (H[b + 1:b + 1 + HORIZON] - c0) / A
    lo = (L_[b + 1:b + 1 + HORIZON] - c0) / A
    cl = (C[b + 1:b + 1 + HORIZON] - c0) / A
    out = {}
    for k in (1, 2, 4, 8, 12, 24):
        out[f"ret_{k}"] = cl[k - 1]
    out["mfe_24"] = max(0.0, hi.max())
    out["mae_24"] = max(0.0, -lo.min())
    out["range_24"] = hi.max() - lo.min()                      # 24本の値幅（向きと無関係な、動きの大きさ）
    for dn in (1, 2):                                          # −dn ATR で損切り、届かなければ24本目の終値（利益は伸ばす）
        k = next((k for k in range(len(lo)) if lo[k] <= -dn), None)
        out[f"run_{dn}"] = cl[-1] if k is None else -float(dn)
    for up, dn in ((0.5, 0.5), (1, 1), (2, 2), (2, 1), (3, 1), (1, 2), (1, 0.5)):
        res = None
        for k in range(len(hi)):
            if lo[k] <= -dn:
                res = -dn
                break
            if hi[k] >= up:
                res = up
                break
        out[f"first_{up:g}_{dn:g}"] = np.nan if res is None else float(res > 0)
        out[f"br_{up:g}_{dn:g}"] = cl[-1] if res is None else res
    return out


def retest_measures(m, b, d, A, Lline):
    """ブレイク後、線まで戻るか・終値で線の内側に戻るか・ブレイク足が否定されるか。"""
    H, L_, C, _ = m.al(d)
    Ld = d * Lline
    lo = L_[b + 1:b + 1 + HORIZON]
    cl = C[b + 1:b + 1 + HORIZON]
    hi = H[b + 1:b + 1 + HORIZON]
    k_ret = next((k for k in range(len(lo)) if lo[k] <= Ld), None)
    k_fail = next((k for k in range(len(cl)) if cl[k] < Ld), None)
    k_neg = next((k for k in range(len(lo)) if lo[k] <= L_[b]), None)
    out = dict(retest=int(k_ret is not None), retest_k=(k_ret + 1 if k_ret is not None else np.nan),
               fail_close=int(k_fail is not None), negate=int(k_neg is not None))
    # 線まで戻った足で、線で買ったとしたときの ±1ATR（線から測る。残りの観測本数まで）
    if k_ret is not None:
        res = None
        if lo[k_ret] <= Ld - A:
            res = -1.0
        else:
            for k in range(k_ret + 1, len(lo)):
                if lo[k] <= Ld - A:
                    res = -1.0
                    break
                if hi[k] >= Ld + A:
                    res = 1.0
                    break
        out["rt_br"] = (cl[-1] - Ld) / A if res is None else res
        # 戻った足の終値の位置（線から、−1〜+1 に丸める）。値動きに偏りがなければ、枠の損益の期待値はこの位置に等しい
        out["rt_start"] = -1.0 if lo[k_ret] <= Ld - A else float(np.clip((cl[k_ret] - Ld) / A, -1, 1))
    else:
        out["rt_br"] = out["rt_start"] = np.nan
    return out


def _bracket(hi, lo, cl, up, dn):
    """hi・lo・cl は基準の価格からの差（ATR 単位）。−dn に先に触れたら −dn、+up なら +up、どちらもなければ最後の終値。"""
    for k in range(len(hi)):
        if lo[k] <= -dn:
            return -dn
        if hi[k] >= up:
            return up
    return cl[-1] if len(cl) else np.nan


def follow_measures(m, b, d, A, Lline):
    """ブレイク足の次の足（本人が実際に入る足）を見てからの値動きと、ブレイクが失敗したあとの値動き。

    観測はブレイク足の後 HORIZON 本まで（区分の境界を越えないよう、基準の足が後ろにずれた分だけ短くなる）。
    n1_*     ：次の足 b+1 の様子（線を保ったか、終値がブレイク足の終値より上か、高値を更新したか、下ヒゲの割合）
    br_n1    ：b+1 の終値から測った ±1ATR の枠（b+2〜b+HORIZON）
    fade_br  ：6本以内に終値が線の内側へ戻った最初の足の終値から、逆向きに測った ±1ATR の枠（正なら、逆張りの利益）
    """
    H, L_, C, O = m.al(d)
    Ld = d * Lline
    end = b + 1 + HORIZON
    q = b + 1
    rng = H[q] - L_[q]
    out = dict(n1_hold=float(L_[q] > Ld), n1_up=float(C[q] > C[b]), n1_newhigh=float(H[q] > H[b]),
               n1_wick=(min(O[q], C[q]) - L_[q]) / rng if rng > 0 else np.nan, n1_ret=(C[q] - C[b]) / A)
    out["br_n1"] = _bracket((H[q + 1:end] - C[q]) / A, (L_[q + 1:end] - C[q]) / A, (C[q + 1:end] - C[q]) / A, 1, 1)
    k = next((k for k in range(b + 1, b + 7) if C[k] < Ld), None)
    out["fail6"] = float(k is not None)
    if k is not None:        # 逆向き：上下を入れ替える
        out["fade_br"] = _bracket((C[k] - L_[k + 1:end]) / A, (C[k] - H[k + 1:end]) / A, (C[k] - C[k + 1:end]) / A, 1, 1)
        out["fail_k"] = k - b
    else:
        out["fade_br"] = out["fail_k"] = np.nan
    return out


def ctx_features(m, b, d, A):
    """文脈の特徴量（足 b の確定時点までのデータだけ）。向きにそろえ、ATR 単位。"""
    H, L_, C, O = m.al(d)
    c0 = C[b]
    f = {}
    f["sess"] = session_of(m.t[b])
    f["wd"] = weekday_ny(m.t[b])
    f["atr_level"] = atr_level(m.atr, b)
    f["ema200_dist"] = d * (m.c[b] - m.ema200[b]) / A
    f["ema50_slope"] = d * (m.ema50[b] - m.ema50[b - 24]) / A if b >= 24 else np.nan
    for k in (24, 120):
        f[f"pre_ret_{k}"] = (c0 - C[b - k]) / A if b >= k else np.nan
    f["pre_run_3"] = (C[b - 1] - C[b - 4]) / A if b >= 4 else np.nan      # ブレイク足の前3本の進み
    for k in (120, 480):
        if b >= k:
            hh, ll = H[b - k:b].max(), L_[b - k:b].min()
            f[f"pos_{k}"] = (c0 - ll) / (hh - ll) if hh > ll else np.nan
            f[f"room_{k}"] = max(0.0, (hh - c0) / A)         # 直近 k 本の高値までの余地（0 なら更新）
        else:
            f[f"pos_{k}"] = f[f"room_{k}"] = np.nan
    rng = H[b] - L_[b]
    top, bot = max(O[b], C[b]), min(O[b], C[b])
    f["bb_size"] = rng / A
    f["bb_body"] = (top - bot) / A
    f["bb_wick_brk"] = (H[b] - top) / rng if rng > 0 else np.nan
    f["bb_wick_opp"] = (bot - L_[b]) / rng if rng > 0 else np.nan
    f["bb_dir"] = float(C[b] > O[b])
    vprev = m.v[b - 24:b]
    f["vol_ratio"] = m.v[b] / vprev.mean() if b >= 24 and vprev.mean() > 0 else np.nan
    return f


def aoi_features(m, e, d, A):
    H, L_, C, _ = m.al(d)
    b, Ld, first = e["b"], d * e["L"], e["first"]
    last = e["touches"][-1]
    f = dict(rebounds=len(e["tips"]), points=e["points"], formation=e["formation"], pokes=len(e["pokes"]),
             n_touch=len(e["touches"]), n_body=len(e["bodies"]), score=e["score"][0])
    f["amp"] = (Ld - L_[first:b].min()) / A                      # 形成中に線からいちばん離れた幅
    f["form_range"] = (H[first:b].max() - L_[first:b].min()) / A
    f["gap_last"] = b - last                                     # 最後の反応からブレイク足まで
    f["dep_last"] = max(0.0, (Ld - L_[last:b].min()) / A)        # 最後の反応のあと線から離れた幅
    f["pen"] = (C[b] - Ld) / A                                   # 線からの抜け幅
    f["touch_rate"] = len(e["touches"]) / e["formation"]
    f["open_below"] = (Ld - m.al(d)[3][b]) / A                   # ブレイク足の始値が線のどれだけ手前か
    return f


# ───────────────────────── 売買の形
def trade(m, b, d, A, spread, entry_mode, sl_mode, tp_mode, Lline=None, horizon=HORIZON):
    """買いの向きにそろえて計算する。bid のデータ：買いは ask で入り bid で決済、売りは bid で入り ask で決済。

    entry_mode: ("close",) / ("pull", x)：次の足で、終値からブレイク足の値幅の x 倍戻った指値 / ("retest", n)：n 本以内に線へ戻った指値
    sl_mode:    ("bar",)：ブレイク足の外 / ("line", k)：線 − k×ATR / ("atr", k)：エントリー − k×ATR
    tp_mode:    ("r", k) / ("atr", k) / ("time", n)：n 本後の終値
    返り値: None（約定せず）または dict(net, risk_atr, win)
    """
    H, L_, C, _ = m.al(d)
    if d == 1:
        buy_adj, exit_adj = spread, 0.0
    else:
        buy_adj, exit_adj = 0.0, -spread          # 反転した価格で、ask の足は bid − spread
    end = min(m.n, b + 1 + horizon)
    Ld = d * Lline if Lline is not None else None
    if entry_mode[0] == "close":
        entry, start = C[b] + buy_adj, b + 1
    else:
        if entry_mode[0] == "pull":
            lim, last = C[b] - entry_mode[1] * (H[b] - L_[b]), b + 1
        else:
            lim, last = Ld + 0.0, min(end - 1, b + entry_mode[1])
        k = next((q for q in range(b + 1, last + 1) if L_[q] <= lim - buy_adj), None)   # 買いは ask、売りは bid が指値に届く
        if k is None:
            return None
        entry, start = lim, k                        # 指値：買いは ask が指値に届く、売りは bid が届く
    if sl_mode[0] == "bar":
        sl = L_[b] - (spread + SL_EXTRA * A)
    elif sl_mode[0] == "line":
        sl = Ld - sl_mode[1] * A
    else:
        sl = entry - sl_mode[1] * A
    R = entry - sl
    if R <= 0:
        return None
    tp = entry + tp_mode[1] * R if tp_mode[0] == "r" else entry + tp_mode[1] * A if tp_mode[0] == "atr" else None
    tlim = start + tp_mode[1] - 1 if tp_mode[0] == "time" else end - 1
    net = None
    for q in range(start, min(end, tlim + 1)):
        same_bar = entry_mode[0] != "close" and q == start
        if L_[q] + exit_adj <= sl:
            net = -1.0
            break
        if tp is not None and not same_bar and H[q] + exit_adj >= tp:   # 指値が約定した足では、TP の到達は数えない（順序が不明）
            net = (tp - entry) / R
            break
    if net is None:
        q = min(end, tlim + 1) - 1
        if q < start:
            return None
        net = (C[q] + exit_adj - entry) / R
    return dict(net=net, risk_atr=R / A, win=float(net > 0))


def main():
    rng = np.random.default_rng(SEED)
    bars = load_bars(ROOT / f"data/ohlcv-1h-dukascopy/{SYM}.json")
    m = Market(bars)
    atr = m.atr

    cache = WORK / f"v84_events_{SYM.lower()}.json"
    if cache.exists():
        ev = json.loads(cache.read_text())
    else:
        ev, _ = v84.detect(bars, v84.PARAMS_V84)
        cache.write_text(json.dumps(ev))
    ex = [e for e in ev if m.split[e["b"]] == "explore"]
    say("# AOI 第8.4版の候補：成績の検証と、判断基準を磨くための診断（探索期間のみ）")
    say(f"データ: {SYM} 1h（Dukascopy bid、{len(bars):,}本）。第8.4版の事象: 全期間 {len(ev):,}件、探索期間 {len(ex):,}件"
        f"（買い {sum(e['dir'] == 'long' for e in ex)}・売り {sum(e['dir'] == 'short' for e in ex)}）")

    # ── 事象の表
    rows = []
    for e in ex:
        d = 1 if e["dir"] == "long" else -1
        b, A = e["b"], e["atr"]
        r = dict(b=b, d=d, dir=e["dir"], t=int(m.t[b]), date=m.date[b], year=int(m.year[b]), hour=int(m.hour[b]), atr=A, L=e["L"])
        r.update(aoi_features(m, e, d, A))
        r.update(ctx_features(m, b, d, A))
        r.update(path_measures(m, b, d, A))
        r.update(retest_measures(m, b, d, A, e["L"]))
        r.update(follow_measures(m, b, d, A, e["L"]))
        for sp in SPREADS:
            for k in (1.0, 1.5, 2.0):
                o = hit_kr(bars, b, d, A, sp, k, SL_EXTRA, HORIZON)
                r[f"net{k:g}_s{sp:g}"] = o["net"]
                r[f"hit{k:g}_s{sp:g}"] = o["hit"]
                if sp == MAIN_SPREAD:
                    r["risk_atr"] = o["risk_atr"]
        rows.append(r)
    T = pd.DataFrame(rows)
    ev_b = set(T["b"] * T["d"])
    # 直前の事象（同じ向き・逆向き）が24本以内にあるか
    allev = sorted((e["b"], 1 if e["dir"] == "long" else -1) for e in ev)
    T["prev_same"] = [sum(1 for (bb, dd) in allev if dd == d and 0 < b - bb <= 24) for b, d in zip(T["b"], T["d"])]
    T["prev_opp"] = [sum(1 for (bb, dd) in allev if dd == -d and 0 < b - bb <= 24) for b, d in zip(T["b"], T["d"])]

    # ── 比較の相手
    # (a) ランダムな足：同じ年・UTC の時・向き
    # (b) 勢いだけの足：直近 FORM_MIN 本の実体の高値を終値で更新した足（第8.4版の事象ではない）。AOI の条件を外した相手
    def body_hi(d):
        _, _, C, O = m.al(d)
        return np.maximum(C, O)
    pool_rand, pool_mom, mom_rows = defaultdict(list), defaultdict(list), []
    for d in (1, -1):
        H, L_, C, _ = m.al(d)
        BH = pd.Series(body_hi(d))
        M = BH.rolling(FORM_MIN).max().shift(1).to_numpy()
        for b in range(500, m.n - HORIZON):
            if m.split[b] != "explore" or not atr[b - 1]:
                continue
            pool_rand[(m.year[b], m.hour[b], d)].append(b)
            if C[b] > M[b] and (b * d) not in ev_b:
                pool_mom[(m.year[b], d)].append(b)
                mom_rows.append((b, d))
    say(f"比較の相手: (a) ランダムな足（同じ年・UTC の時・向き、事象1件につき{K_RAND}本）  "
        f"(b) 勢いだけの足＝直近{FORM_MIN}本の実体の高値（安値）を終値で更新した足のうち事象でないもの {len(mom_rows):,}本")

    def measure(b, d):
        A = atr[b - 1]
        r = dict(b=b, d=d, date=m.date[b], year=int(m.year[b]), hour=int(m.hour[b]), atr=A)
        r.update(ctx_features(m, b, d, A))
        r.update(path_measures(m, b, d, A))
        for k in (1.0, 1.5):
            o = hit_kr(bars, b, d, A, MAIN_SPREAD, k, SL_EXTRA, HORIZON)
            r[f"net{k:g}_s{MAIN_SPREAD:g}"] = o["net"] if o else np.nan
            if o:
                r["risk_atr"] = o["risk_atr"]
        o = hit_kr(bars, b, d, A, 0.0, 1.0, SL_EXTRA, HORIZON)
        r["net1_s0"] = o["net"] if o else np.nan
        return r

    MOM = pd.DataFrame([measure(b, d) for b, d in mom_rows])
    rnd = random.Random(SEED)
    rr = []
    for b, d in zip(T["b"], T["d"]):
        cand = [i for i in pool_rand[(m.year[b], m.hour[b], d)] if i != b]
        for i in rnd.sample(cand, min(K_RAND, len(cand))):
            r = measure(i, d)
            r["event_b"] = b
            rr.append(r)
    RND = pd.DataFrame(rr)
    # リスク幅もそろえたランダムな足（backtest_rr.py と同じ選び方）
    pool = build_pool(bars, atr, "explore", HORIZON, MAIN_SPREAD, SL_EXTRA)
    rnd2 = random.Random(SEED)
    rr = []
    for b, d, r0 in zip(T["b"], T["d"], T["risk_atr"]):
        cand = [i for i, r in pool[(m.year[b], m.hour[b], d)] if i != b and abs(r - r0) <= 0.2 * r0]
        for i in rnd2.sample(cand, min(K_RAND, len(cand))):
            row = dict(event_b=b)
            for k in (1.0, 1.5):
                o = hit_kr(bars, i, d, atr[i - 1], MAIN_SPREAD, k, SL_EXTRA, HORIZON)
                row[f"net{k:g}"] = o["net"]
                row[f"hit{k:g}"] = o["hit"]
            rr.append(row)
    RNDR = pd.DataFrame(rr)

    T.to_csv(WORK / f"v84_diag_events{CFG['tag']}.csv", index=False)
    MOM.to_csv(WORK / f"v84_diag_momentum{CFG['tag']}.csv", index=False)

    # ═════════ 1. 成績
    say()
    say("## 1. 成績（ブレイク足の終値で入る。SL はブレイク足の外。24本で期限）")
    srows = []
    for sp in SPREADS:
        for k in (1.0, 1.5, 2.0):
            for lab, g in (("全体", T), ("買い", T[T.d == 1]), ("売り", T[T.d == -1])):
                x = g[f"net{k:g}_s{sp:g}"].to_numpy()
                w = int(g[f"hit{k:g}_s{sp:g}"].sum())
                lo, hi = boot_ci(x, g["date"], rng)
                wl, wh = wilson(w, len(g))
                gain, loss = x[x > 0].sum(), -x[x < 0].sum()
                srows.append(dict(spread=sp, k=k, set=lab, n=len(g), win=w / len(g), win_lo=wl, win_hi=wh, net=x.mean(),
                                  net_lo=lo, net_hi=hi, total=x.sum(), pf=gain / loss))
    S = pd.DataFrame(srows)
    S.to_csv(OUT / "performance.csv", index=False, float_format="%.6g")
    for sp in SPREADS:
        say(f"### スプレッド {px(sp)}" + ("（主）" if sp == MAIN_SPREAD else "（コストなし）" if sp == 0 else ""))
        for r in S[S.spread == sp].itertuples():
            say(f"- RR 1:{r.k:g} {r.set}: {r.n:,}件 勝率 {r.win:.1%}（{r.win_lo:.1%}〜{r.win_hi:.1%}） "
                f"Net R {r.net:+.3f}（{r.net_lo:+.3f}〜{r.net_hi:+.3f}） 合計 {r.total:+.1f}R PF {r.pf:.2f}")
    say(f"### 条件をそろえたランダムな足（同じ年・時・向き、R ÷ ATR ±20%）との差（スプレッド {px(MAIN_SPREAD)}）")
    for k in (1.0, 1.5):
        dd = T.merge(RNDR.groupby("event_b")[f"net{k:g}"].mean().rename("r").reset_index(), left_on="b", right_on="event_b")
        diff = dd[f"net{k:g}_s{MAIN_SPREAD:g}"] - dd["r"]
        lo, hi = boot_ci(diff, dd["date"], rng)
        say(f"- RR 1:{k:g}: ランダムな足 Net R {RNDR[f'net{k:g}'].mean():+.3f}（{len(RNDR):,}本、勝率 {RNDR[f'hit{k:g}'].mean():.1%}）  "
            f"事象 − ランダム {diff.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        for d, lab in ((1, "買い"), (-1, "売り")):
            q = dd.d == d
            lo, hi = boot_ci(diff[q], dd.loc[q, "date"], rng)
            say(f"  - {lab}: 差 {diff[q].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    say("### 年ごと（RR 1:1）とコストの重さ")
    yr = []
    for y, g in T.groupby("year"):
        yr.append(dict(year=y, n=len(g), net_s035=g[f"net1_s{MAIN_SPREAD:g}"].mean(), net_s0=g["net1_s0"].mean(),
                       atr_med=g["atr"].median(), risk_usd_med=(g["risk_atr"] * g["atr"]).median(),
                       cost_r=(2 * MAIN_SPREAD / (g["risk_atr"] * g["atr"])).mean() / 2))
        say(f"- {y}: {len(g)}件 Net R {yr[-1]['net_s035']:+.3f}（コストなし {yr[-1]['net_s0']:+.3f}） "
            f"ATR の中央値 {px(yr[-1]['atr_med'])}  R の中央値 {px(yr[-1]['risk_usd_med'])}  スプレッド ÷ R {yr[-1]['cost_r']:.1%}")
    Y = pd.DataFrame(yr)
    Y.to_csv(OUT / "by_year.csv", index=False, float_format="%.6g")
    say(f"プラスの年: スプレッド {px(MAIN_SPREAD)} で {int((Y.net_s035 > 0).sum())}/{len(Y)}、コストなしで {int((Y.net_s0 > 0).sum())}/{len(Y)}")

    # ═════════ 2. 値動きの経路
    say()
    say("## 2. ブレイク後の値動き（ブレイク足の終値から、ATR 単位、スプレッドなし。SL・TP と切り離した値動き）")
    prow = []
    for lab, g in (("事象", T), ("事象 買い", T[T.d == 1]), ("事象 売り", T[T.d == -1]), ("(a) ランダムな足", RND),
                   ("(b) 勢いだけの足", MOM), ("(b) 買い", MOM[MOM.d == 1]), ("(b) 売り", MOM[MOM.d == -1])):
        r = dict(set=lab, n=len(g))
        for k in (1, 2, 4, 8, 12, 24):
            r[f"ret_{k}"] = g[f"ret_{k}"].mean()
        r["mfe"], r["mae"] = g["mfe_24"].median(), g["mae_24"].median()
        for c_ in ("br_1_1", "br_2_2", "br_2_1", "br_3_1", "br_1_2", "br_1_0.5"):
            r[c_] = g[c_].mean()
        r["first_1_1"] = g["first_1_1"].mean()
        prow.append(r)
        say(f"- {lab}（{len(g):,}）: 平均の進み 1本 {r['ret_1']:+.3f} 2本 {r['ret_2']:+.3f} 4本 {r['ret_4']:+.3f} 8本 {r['ret_8']:+.3f} "
            f"12本 {r['ret_12']:+.3f} 24本 {r['ret_24']:+.3f} ／ 最大の順行 {r['mfe']:.2f}・逆行 {r['mae']:.2f}（中央値） ／ "
            f"+1 が −1 より先 {r['first_1_1']:.1%}")
    pd.DataFrame(prow).to_csv(OUT / "paths.csv", index=False, float_format="%.6g")
    say("### 事象と比較の相手の差（24本後の進み・±1ATR の枠の損益）")
    for lab, g in (("(a) ランダムな足", RND), ("(b) 勢いだけの足", MOM)):
        for c_ in ("ret_4", "ret_24", "br_1_1", "br_2_1"):
            lo, hi = boot_diff(T[c_], T["date"], g[c_], g["date"], rng)
            say(f"- 事象 − {lab} {c_}: {T[c_].mean() - g[c_].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    say("### 上下の枠（+x ATR と −y ATR のどちらに先に届くか。期限切れは24本目の終値。平均の損益は ATR 単位、ランダムウォークなら0）")
    for c_ in ("br_0.5_0.5", "br_1_1", "br_2_2", "br_2_1", "br_3_1", "br_1_2", "br_1_0.5"):
        lo, hi = boot_ci(T[c_], T["date"], rng)
        say(f"- +{c_.split('_')[1]} / −{c_.split('_')[2]}: 事象 {T[c_].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  "
            f"ランダム {RND[c_].mean():+.3f}  勢いだけ {MOM[c_].mean():+.3f}")
    say("### 線への戻り")
    n = len(T)
    say(f"- 24本以内に線まで戻る（安値が線に触れる）: {T.retest.mean():.1%}（戻るまでの本数の中央値 {T.retest_k.median():.0f}本、"
        f"3本以内 {(T.retest_k <= 3).mean():.1%}）")
    say(f"- 終値で線の内側に戻る: {T.fail_close.mean():.1%}   ブレイク足の安値（高値）を割る: {T.negate.mean():.1%}")
    g = T[T.retest == 1]
    lo, hi = boot_ci(g["rt_br"], g["date"], rng)
    say(f"- 線まで戻った足で、線で入ったとした ±1ATR の枠（線から測る）: {len(g)}件 平均 {g.rt_br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    ex_ = g.rt_br - g.rt_start
    lo, hi = boot_ci(ex_, g["date"], rng)
    say(f"  - 戻った足の終値の位置は線から平均 {g.rt_start.mean():+.3f}ATR。その位置からの上積み（偏りがなければ0）: {ex_.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
    g0 = T[T.retest == 0]
    say(f"- 線まで戻らなかった事象 {len(g0)}件（{len(g0) / n:.1%}）: 24本後の進み {g0.ret_24.mean():+.2f}、最大の順行の中央値 {g0.mfe_24.median():.2f}  "
        f"／ 戻った事象: 24本後 {g.ret_24.mean():+.2f}、最大の順行の中央値 {g.mfe_24.median():.2f}")

    # ═════════ 3. 特徴量ごとの成果
    say()
    say(f"## 3. 特徴量ごとの成果（成果は ±1ATR の枠の損益 br_1_1＝スプレッドなし・SL と無関係、と Net R 1:1＝スプレッド {px(MAIN_SPREAD)}）")
    say("ρ はスピアマンの順位相関。p は日ごとのまとまりを考えない値で、甘い目安。q は試した特徴量の数で補正した値（Benjamini–Hochberg）。")
    say("「年」は、年ごとに上位半分 − 下位半分を見たとき、全体と同じ向きだった年の数。")
    from scipy import stats
    AOI_F = ["rebounds", "points", "formation", "pokes", "n_touch", "n_body", "score", "amp", "form_range", "gap_last",
             "dep_last", "touch_rate", "pen", "open_below", "prev_same", "prev_opp"]
    CTX_F = ["atr_level", "ema200_dist", "ema50_slope", "pre_ret_24", "pre_ret_120", "pre_run_3", "pos_120", "pos_480",
             "room_120", "room_480", "bb_size", "bb_body", "bb_wick_brk", "bb_wick_opp", "vol_ratio", "risk_atr", "hour", "wd"]

    def scan(G, feats, label, ycols):
        out = []
        for f in feats:
            g = G[[f, "year", "date"] + ycols].dropna()
            if g[f].nunique() < 2:
                continue
            r = dict(set=label, feature=f, n=len(g))
            for y in ycols:
                rho, p = stats.spearmanr(g[f], g[y])
                med = g[f].median()
                hi_, lo_ = g[g[f] > med], g[g[f] <= med]
                if len(hi_) == 0 or len(lo_) == 0:
                    hi_, lo_ = g[g[f] >= med], g[g[f] < med]
                diff = hi_[y].mean() - lo_[y].mean()
                same = tot = 0
                for _, gy in g.groupby("year"):
                    a, b_ = gy[gy[f] > med][y], gy[gy[f] <= med][y]
                    if len(a) >= 10 and len(b_) >= 10:
                        tot += 1
                        same += int(np.sign(a.mean() - b_.mean()) == np.sign(diff))
                r.update({f"rho_{y}": rho, f"p_{y}": p, f"diff_{y}": diff, f"years_{y}": f"{same}/{tot}"})
                try:
                    qs = pd.qcut(g[f], 3, duplicates="drop")
                    r[f"bins_{y}"] = " | ".join(f"{iv.left:.2f}〜{iv.right:.2f}: {v:+.3f}（{c}）"
                                                for iv, v, c in zip(qs.cat.categories, g.groupby(qs, observed=True)[y].mean(),
                                                                    g.groupby(qs, observed=True)[y].size()))
                except ValueError:
                    r[f"bins_{y}"] = ""
            out.append(r)
        D = pd.DataFrame(out)
        for y in ycols:
            p = D[f"p_{y}"].to_numpy()
            order = np.argsort(p)
            q = np.empty(len(p))
            prev = 1.0
            for rank, i in enumerate(order[::-1]):
                prev = min(prev, p[i] * len(p) / (len(p) - rank))
                q[i] = prev
            D[f"q_{y}"] = q
        return D

    Y1, Y2 = "br_1_1", f"net1_s{MAIN_SPREAD:g}"
    SC = scan(T, AOI_F + CTX_F, "事象", [Y1, Y2])
    SCm = scan(MOM, CTX_F, "勢いだけの足", [Y1, Y2])
    pd.concat([SC, SCm]).to_csv(OUT / "feature_scan.csv", index=False, float_format="%.5g")
    for D, lab in ((SC, f"事象（{len(T):,}件、特徴量 {len(SC)}）"), (SCm, f"(b) 勢いだけの足（{len(MOM):,}本、特徴量 {len(SCm)}）")):
        say(f"### {lab}")
        for r in D.sort_values(f"p_{Y1}").to_dict("records"):
            say(f"- {r['feature']}: 枠 ρ {r['rho_' + Y1]:+.3f} p {r['p_' + Y1]:.3f} q {r['q_' + Y1]:.2f} "
                f"年 {r['years_' + Y1]} ／ Net R ρ {r['rho_' + Y2]:+.3f} p {r['p_' + Y2]:.3f} "
                f"q {r['q_' + Y2]:.2f} 年 {r['years_' + Y2]}")
            say(f"    枠の3分位: {r['bins_' + Y1]}")
    say("### 区分ごと（事象）")
    crow = []
    for f, name in (("sess", "時間帯（NY時間）"), ("wd", "曜日（NY時間、0=月）"), ("dir", "向き"), ("points", "独立した点"), ("rebounds", "反発の数"),
                    ("prev_opp", "24本以内に逆向きの事象"), ("prev_same", "24本以内に同じ向きの事象"), ("year", "年")):
        say(f"- {name}")
        for v, g in T.groupby(f):
            if len(g) < 20:
                continue
            lo, hi = boot_ci(g[Y1], g["date"], rng, b=500)
            crow.append(dict(feature=f, value=v, n=len(g), br=g[Y1].mean(), br_lo=lo, br_hi=hi, net=g[Y2].mean(),
                             net0=g["net1_s0"].mean()))
            say(f"    {v}: {len(g)}件 枠 {g[Y1].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}） Net R {g[Y2].mean():+.3f}（コストなし {g['net1_s0'].mean():+.3f}）")
    say("- 時間帯（(b) 勢いだけの足）")
    for v, g in MOM.groupby("sess"):
        say(f"    {v}: {len(g):,}本 枠 {g[Y1].mean():+.3f} Net R {g[Y2].mean():+.3f}")
    pd.DataFrame(crow).to_csv(OUT / "categories.csv", index=False, float_format="%.5g")

    # 本人の仮説 H-F18：反応 → 大きく離れる → 急いで戻ってそのままブレイク
    say("### 本人の仮説 H-F18（反応のあと大きく離れ、戻ってそのままブレイクした形は伸びない）")
    for thr in (2.0, 3.0, 4.0):
        g, o_ = T[T.dep_last >= thr], T[T.dep_last < thr]
        lo, hi = boot_diff(g[Y1], g["date"], o_[Y1], o_["date"], rng)
        say(f"- 最後の反応のあと線から {thr:g}×ATR 以上離れた事象 {len(g)}件: 枠 {g[Y1].mean():+.3f}、それ以外 {len(o_)}件 {o_[Y1].mean():+.3f}  "
            f"差 {g[Y1].mean() - o_[Y1].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）  Net R {g[Y2].mean():+.3f} と {o_[Y2].mean():+.3f}")

    # ═════════ 4. 売買の形
    say()
    say(f"## 4. 売買の形を変える（スプレッド {px(MAIN_SPREAD)}、24本で期限。Net R は約定した取引の平均、合計は R の合計）")
    grid = []
    entries = [("終値", ("close",)), ("次の足で値幅の25%戻り", ("pull", 0.25)), ("次の足で値幅の50%戻り", ("pull", 0.5)),
               ("6本以内に線へ戻り", ("retest", 6)), ("24本以内に線へ戻り", ("retest", 24))]
    sls = [("ブレイク足の外", ("bar",)), ("線 − 0.5ATR", ("line", 0.5)), ("線 − 1ATR", ("line", 1.0)),
           ("エントリー − 1ATR", ("atr", 1.0)), ("エントリー − 2ATR", ("atr", 2.0))]
    tps = [("1R", ("r", 1.0)), ("1.5R", ("r", 1.5)), ("2R", ("r", 2.0)), ("3R", ("r", 3.0)), ("4本後", ("time", 4)),
           ("12本後", ("time", 12)), ("24本後", ("time", 24))]
    for en, em in entries:
        for sn, sm in sls:
            for tn, tm in tps:
                res = [(trade(m, b, d, A, MAIN_SPREAD, em, sm, tm, Lline=L), dte)
                       for b, d, A, L, dte in zip(T["b"], T["d"], T["atr"], T["L"], T["date"])]
                res = [(r, dte) for r, dte in res if r]
                if len(res) < 30:
                    continue
                x = np.array([r["net"] for r, _ in res])
                lo, hi = boot_ci(x, [dte for _, dte in res], rng, b=500)
                grid.append(dict(entry=en, sl=sn, tp=tn, n=len(x), fill=len(x) / len(T), win=(x > 0).mean(), net=x.mean(),
                                 net_lo=lo, net_hi=hi, total=x.sum(), risk_atr=np.median([r["risk_atr"] for r, _ in res])))
    G = pd.DataFrame(grid)
    G.to_csv(OUT / "structure_grid.csv", index=False, float_format="%.5g")
    say(f"試した組み合わせ {len(G)} 通り。Net R の平均がプラス {int((G.net > 0).sum())} 通り、95%区間の下限がプラス {int((G.net_lo > 0).sum())} 通り")
    say("### 入り方 × SL ごと（TP 1R・2R・24本後）")
    for (en, sn), g in G.groupby(["entry", "sl"], sort=False):
        s = "  ".join(f"{r.tp} {r.net:+.3f}" for r in g.itertuples() if r.tp in ("1R", "2R", "24本後"))
        say(f"- {en} ／ {sn}（約定 {g.fill.iloc[0]:.0%}、R の中央値 {g.risk_atr.iloc[0]:.2f}ATR）: {s}")
    say("### Net R の平均が大きい順（上位8）と小さい順（下位5）")
    for r in G.sort_values("net", ascending=False).head(8).itertuples():
        say(f"- {r.entry} ／ {r.sl} ／ {r.tp}: {r.n}件 勝率 {r.win:.1%} Net R {r.net:+.3f}（{r.net_lo:+.3f}〜{r.net_hi:+.3f}） 合計 {r.total:+.1f}R")
    for r in G.sort_values("net").head(5).itertuples():
        say(f"- {r.entry} ／ {r.sl} ／ {r.tp}: {r.n}件 勝率 {r.win:.1%} Net R {r.net:+.3f}（{r.net_lo:+.3f}〜{r.net_hi:+.3f}） 合計 {r.total:+.1f}R")

    # ═════════ 5. 組み合わせた予測
    say()
    say("## 5. 特徴量を組み合わせた予測（学習に使っていない年で評価）")
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.impute import SimpleImputer

    def loyo(G, feats, ycol, label):
        g = G.dropna(subset=[ycol]).copy()
        X = g[feats].astype(float).to_numpy()
        y = (g[ycol] > 0).astype(int).to_numpy()
        res = {}
        for name, mk in (("ロジスティック回帰", lambda: make_pipeline(SimpleImputer(strategy="median"), StandardScaler(),
                                                              LogisticRegression(C=0.1, max_iter=2000))),
                         ("勾配ブースティング", lambda: HistGradientBoostingClassifier(max_depth=3, max_iter=150, learning_rate=0.05,
                                                                              random_state=SEED))):
            pred = np.full(len(g), np.nan)
            for yv in sorted(g["year"].unique()):
                te = (g["year"] == yv).to_numpy()
                if te.sum() < 20 or len(set(y[~te])) < 2:
                    continue
                mdl = mk().fit(X[~te], y[~te])
                pred[te] = mdl.predict_proba(X[te])[:, 1]
            ok = ~np.isnan(pred)
            auc = roc_auc_score(y[ok], pred[ok])
            ra = np.random.default_rng(SEED)
            bs = []
            idx = np.flatnonzero(ok)
            for _ in range(500):
                s = ra.choice(idx, len(idx))
                if len(set(y[s])) == 2:
                    bs.append(roc_auc_score(y[s], pred[s]))
            top = g[ok][pred[ok] >= np.quantile(pred[ok], 2 / 3)]
            bot = g[ok][pred[ok] <= np.quantile(pred[ok], 1 / 3)]
            say(f"- {label} ／ {name}: AUC {auc:.3f}（{np.percentile(bs, 2.5):.3f}〜{np.percentile(bs, 97.5):.3f}）  "
                f"予測の上位1/3 の {ycol} {top[ycol].mean():+.3f}（{len(top)}） 下位1/3 {bot[ycol].mean():+.3f}（{len(bot)}）")
            res[name] = auc
        return res
    T["d_long"] = (T.d == 1).astype(float)
    MOM["d_long"] = (MOM.d == 1).astype(float)
    T["sess_n"] = T["sess"].str[0].astype(float)
    MOM["sess_n"] = MOM["sess"].str[0].astype(float)
    ctxf = [f for f in CTX_F if f != "risk_atr"] + ["d_long", "sess_n"]
    loyo(T, AOI_F + ctxf, Y1, "事象：AOI ＋ 文脈の特徴量 → 枠 ±1ATR")
    loyo(T, AOI_F, Y1, "事象：AOI の特徴量だけ → 枠 ±1ATR")
    loyo(T, ctxf, Y1, "事象：文脈の特徴量だけ → 枠 ±1ATR")
    loyo(T, AOI_F + ctxf + ["risk_atr"], Y2, "事象：すべて → Net R 1:1")
    loyo(MOM, ctxf, Y1, "(b) 勢いだけの足：文脈の特徴量 → 枠 ±1ATR")

    # ═════════ 6. 手がかりの確かめ
    say()
    say("## 6. 手がかりの確かめ（上の結果を見てから足した集計。事後の切り口であることに注意）")
    say("### 6.1 動きの大きさと、利益を伸ばす形（事象と比較の相手）")
    for c_, name in (("range_24", "24本の値幅（ATR）"), ("run_1", "−1ATR で損切り・24本後に決済（ATR）"),
                     ("run_2", "−2ATR で損切り・24本後に決済（ATR）"), ("br_3_1", "+3 / −1 の枠（ATR）")):
        lo, hi = boot_ci(T[c_], T["date"], rng)
        s_ = f"- {name}: 事象 {T[c_].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）"
        for lab, g in (("ランダム", RND), ("勢いだけ", MOM)):
            lo, hi = boot_diff(T[c_], T["date"], g[c_], g["date"], rng)
            s_ += f"  {lab} {g[c_].mean():+.3f}・差 {T[c_].mean() - g[c_].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）"
        say(s_)
    say("### 6.2 上位の流れ・レンジの中の位置（向きごと。金は期間を通じて上昇しているので、買いと売りを分けて見る）")
    hrow = []
    for lab, G in (("事象", T), ("(b) 勢いだけの足", MOM)):
        for dname, g0 in (("買い", G[G.d == 1]), ("売り", G[G.d == -1]), ("両方", G)):
            for f, cut, desc in (("room_480", None, "20日（480本）の高値・安値までの余地"), ("ema200_dist", None, "200EMA からの距離（順方向が正）"),
                                 ("pos_480", None, "20日の値幅の中の位置（順方向の端が1）")):
                g = g0.dropna(subset=[f])
                a = g[g[f] <= 0] if f == "room_480" else g[g[f] > 0] if f == "ema200_dist" else g[g[f] >= 0.9]
                o_ = g.drop(a.index)
                nm = {"room_480": "20日の高値・安値を終値で更新", "ema200_dist": "200EMA の順方向側", "pos_480": "20日の値幅の端 10% 以内"}[f]
                lo, hi = boot_diff(a[Y1], a["date"], o_[Y1], o_["date"], rng, b=1000)
                ys = sum(1 for _, gy in g.groupby("year")
                         if (gy.index.isin(a.index)).sum() >= 10 and (~gy.index.isin(a.index)).sum() >= 10
                         and gy[gy.index.isin(a.index)][Y1].mean() > gy[~gy.index.isin(a.index)][Y1].mean())
                yt = sum(1 for _, gy in g.groupby("year")
                         if (gy.index.isin(a.index)).sum() >= 10 and (~gy.index.isin(a.index)).sum() >= 10)
                hrow.append(dict(set=lab, dir=dname, cond=nm, n_in=len(a), n_out=len(o_), br_in=a[Y1].mean(), br_out=o_[Y1].mean(),
                                 diff=a[Y1].mean() - o_[Y1].mean(), lo=lo, hi=hi, net_in=a[Y2].mean(), net_out=o_[Y2].mean(),
                                 net0_in=a["net1_s0"].mean(), net0_out=o_["net1_s0"].mean(), years=f"{ys}/{yt}"))
                say(f"- {lab} {dname} ／ {nm}: 該当 {len(a):,} 枠 {a[Y1].mean():+.3f}、非該当 {len(o_):,} 枠 {o_[Y1].mean():+.3f}  "
                    f"差 {a[Y1].mean() - o_[Y1].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}） 該当が上回った年 {ys}/{yt}  "
                    f"Net R（コストなし）{a['net1_s0'].mean():+.3f} と {o_['net1_s0'].mean():+.3f}")
    pd.DataFrame(hrow).to_csv(OUT / "context_checks.csv", index=False, float_format="%.5g")
    say("### 6.3 薄い時間（NY クローズ後 17〜20時 と、週明けの日曜）を除いた場合")
    thin = (T.sess == "1_ny_close") | (T.wd == 6)
    for lab, g in (("薄い時間", T[thin]), ("それ以外", T[~thin])):
        lo, hi = boot_ci(g[Y2], g["date"], rng)
        say(f"- {lab}: {len(g)}件 枠 {g[Y1].mean():+.3f} Net R {g[Y2].mean():+.3f}（{lo:+.3f}〜{hi:+.3f}） コストなし {g['net1_s0'].mean():+.3f}")
    thin_m = (MOM.sess == "1_ny_close") | (MOM.wd == 6)
    say(f"- (b) 勢いだけの足: 薄い時間 {int(thin_m.sum()):,}本 枠 {MOM[thin_m][Y1].mean():+.3f} Net R {MOM[thin_m][Y2].mean():+.3f}、"
        f"それ以外 枠 {MOM[~thin_m][Y1].mean():+.3f} Net R {MOM[~thin_m][Y2].mean():+.3f}")

    OE = None
    if SYM == "XAUUSD":
        # ═════════ 7. ほかの銘柄
        say()
        say("## 7. ほかの銘柄（OANDA 1h、data/ohlcv-1h-oanda。同じ暦の区分で探索期間だけ。スプレッドなしの値動きだけを見る）")
        orow, omom, oev, oall = [], [], [], []
        for path in sorted((ROOT / "data/ohlcv-1h-oanda").glob("*.json")):
            sym = path.stem
            if sym == "XAUUSD":
                continue
            bs = load_bars(path)
            mk = Market(bs)
            evs, _ = v84.detect(bs, v84.PARAMS_V84)
            evs = [e for e in evs if mk.split[e["b"]] == "explore" and e["b"] >= 500 and e["b"] + HORIZON < mk.n]
            keys = {e["b"] * (1 if e["dir"] == "long" else -1) for e in evs}
            for e in evs:
                d = 1 if e["dir"] == "long" else -1
                r = dict(sym=sym, d=d, date=sym + mk.date[e["b"]], grp="事象")
                r.update(path_measures(mk, e["b"], d, e["atr"]))
                r.update(ctx_features(mk, e["b"], d, e["atr"]))
                r.update(retest_measures(mk, e["b"], d, e["atr"], e["L"]))
                r.update(follow_measures(mk, e["b"], d, e["atr"], e["L"]))
                oev.append(r)
            for d in (1, -1):
                H, L_, C, O = mk.al(d)
                M = pd.Series(np.maximum(C, O)).rolling(FORM_MIN).max().shift(1).to_numpy()
                for b in range(500, mk.n - HORIZON):
                    if mk.split[b] != "explore" or not mk.atr[b - 1] or not C[b] > M[b] or (b * d) in keys:
                        continue
                    r = dict(sym=sym, d=d, date=sym + mk.date[b], grp="勢いだけ")
                    r.update(path_measures(mk, b, d, mk.atr[b - 1]))
                    r.update(ctx_features(mk, b, d, mk.atr[b - 1]))
                    omom.append(r)
            ra = random.Random(SEED)
            okb = [b for b in range(500, mk.n - HORIZON) if mk.split[b] == "explore" and mk.atr[b - 1]]
            for b in ra.sample(okb, min(600, len(okb))):       # 全部の足から無作為（買い・売りの両方）。枠の計算そのものの偏りの目安
                for d in (1, -1):
                    r = dict(sym=sym, d=d, date=sym + mk.date[b])
                    r.update(path_measures(mk, b, d, mk.atr[b - 1]))
                    oall.append(r)
            orow.append(dict(sym=sym, bars=mk.n, events=len(evs)))
        OE, OM, OA = pd.DataFrame(oev), pd.DataFrame(omom), pd.DataFrame(oall)
        OE.to_csv(WORK / "v84_diag_other_events.csv", index=False)
        say("銘柄と事象の数: " + "、".join(f"{r['sym']} {r['events']}" for r in orow) + f"  計 {len(OE)}件。勢いだけの足 {len(OM):,}本")
        for lab, g in (("事象", OE), ("勢いだけの足", OM), ("無作為な足（買い・売りの両方。枠の偏りの目安）", OA)):
            lo, hi = boot_ci(g["br_1_1"], g["date"], rng, b=1000)
            say(f"- {lab}（{len(g):,}）: ±1ATR の枠 {g.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}） 24本後 {g.ret_24.mean():+.3f} "
                f"−1ATR 損切り・24本後 {g.run_1.mean():+.3f} 24本の値幅 {g.range_24.mean():.2f}")
        lo, hi = boot_diff(OE["br_1_1"], OE["date"], OM["br_1_1"], OM["date"], rng)
        say(f"- 事象 − 勢いだけ（枠）: {OE.br_1_1.mean() - OM.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        lo, hi = boot_diff(OE["br_1_1"], OE["date"], OA["br_1_1"], OA["date"], rng)
        say(f"- 事象 − 無作為な足（枠）: {OE.br_1_1.mean() - OA.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        lo, hi = boot_diff(OM["br_1_1"], OM["date"], OA["br_1_1"], OA["date"], rng)
        say(f"- 勢いだけ − 無作為な足（枠）: {OM.br_1_1.mean() - OA.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        say("- 銘柄の種類ごと（事象の枠 ／ 勢いだけ ／ 無作為）: " + "  ".join(
            f"{nm} {OE[OE.sym.isin(ss)].br_1_1.mean():+.3f}（{OE.sym.isin(ss).sum()}）／{OM[OM.sym.isin(ss)].br_1_1.mean():+.3f}／{OA[OA.sym.isin(ss)].br_1_1.mean():+.3f}"
            for nm, ss in (("指数", ["JP225USD", "NAS100USD", "SPX500USD", "US30USD"]),
                           ("FX・BTC", ["AUDJPY", "AUDUSD", "BTCUSD", "EURAUD", "GBPAUD", "GBPJPY", "NZDUSD", "USDCHF", "USDJPY"]))))
        say(f"- 事象: 24本以内に線まで戻る {OE.retest.mean():.1%}、終値で線の内側に戻る {OE.fail_close.mean():.1%}、ブレイク足の否定 {OE.negate.mean():.1%}")
        for lab, g in (("事象", OE), ("勢いだけの足", OM)):
            for f, nm in (("room_480", "20日の高値・安値を終値で更新"), ("ema200_dist", "200EMA の順方向側")):
                gg = g.dropna(subset=[f])
                a = gg[gg[f] <= 0] if f == "room_480" else gg[gg[f] > 0]
                o_ = gg.drop(a.index)
                lo, hi = boot_diff(a["br_1_1"], a["date"], o_["br_1_1"], o_["date"], rng, b=1000)
                say(f"- {lab} ／ {nm}: 該当 {len(a):,} 枠 {a.br_1_1.mean():+.3f}、非該当 {len(o_):,} 枠 {o_.br_1_1.mean():+.3f}  "
                    f"差 {a.br_1_1.mean() - o_.br_1_1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")

    # ═════════ 8. 次の足を見てから・失敗したあと
    say()
    say("## 8. ブレイク足の次の足を見てから入る場合と、ブレイクが失敗したあと（±1ATR の枠、スプレッドなし。事後に足した集計）")
    for lab, G in ((SYM, T),) + ((("ほかの13銘柄", OE),) if OE is not None else ()):
        say(f"### {lab}（事象 {len(G):,}件）")
        lo, hi = boot_ci(G["br_n1"].dropna(), G.loc[G.br_n1.notna(), "date"], rng, b=1000)
        say(f"- 次の足の終値から（条件なし）: {G.br_n1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        conds = (("次の足の安値が線を保った", G.n1_hold == 1), ("次の足の安値が線に触れた", G.n1_hold == 0),
                 ("次の足の終値がブレイク足の終値より上", G.n1_up == 1), ("次の足の終値がブレイク足の終値以下", G.n1_up == 0),
                 ("次の足が高値を更新", G.n1_newhigh == 1), ("線を保ち、終値も上", (G.n1_hold == 1) & (G.n1_up == 1)),
                 ("線を保ち、下ヒゲが値幅の3割以上で、終値も上", (G.n1_hold == 1) & (G.n1_up == 1) & (G.n1_wick >= 0.3)),
                 ("線に触れたが、終値は線の上", (G.n1_hold == 0) & (G.fail_k != 1)))
        for nm, q in conds:
            g = G[q & G.br_n1.notna()]
            if len(g) < 30:
                continue
            lo, hi = boot_ci(g["br_n1"], g["date"], rng, b=1000)
            say(f"- {nm}: {len(g)}件（{len(g) / len(G):.0%}） 枠 {g.br_n1.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        g = G[G.fade_br.notna()]
        lo, hi = boot_ci(g["fade_br"], g["date"], rng, b=1000)
        say(f"- 6本以内に終値が線の内側へ戻った事象 {len(g)}件（{len(g) / len(G):.0%}）。その終値から逆向きに測った枠: "
            f"{g.fade_br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")
        for kk in (1, 2):
            gk = g[g.fail_k <= kk]
            lo, hi = boot_ci(gk["fade_br"], gk["date"], rng, b=1000)
            say(f"  - {kk}本以内に戻った {len(gk)}件: {gk.fade_br.mean():+.3f}（{lo:+.3f}〜{hi:+.3f}）")

    (OUT / "summary.out").write_text("\n".join(lines) + "\n")
    plot(T, RND, MOM, SC, Y)


def plot(T, RND, MOM, SC, Y):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams["font.family"] = ["Noto Sans CJK JP", "sans-serif"]
    ks = [1, 2, 4, 8, 12, 24]
    fig, ax = plt.subplots(1, 2, figsize=(11, 4), dpi=150)
    for lab, g, c in (("第8.4版の事象", T, "#2a78d6"), ("勢いだけの足", MOM, "#eb6834"), ("ランダムな足", RND, "#888888")):
        ax[0].plot(ks, [g[f"ret_{k}"].mean() for k in ks], marker="o", ms=4, lw=1.8, color=c, label=f"{lab}（{len(g):,}）")
    ax[0].axhline(0, color="#bbb", lw=0.8)
    ax[0].set_xlabel("ブレイク足からの本数")
    ax[0].set_ylabel("平均の進み（ATR、ブレイク方向が正）")
    ax[0].set_title("ブレイク後の平均の値動き（スプレッドなし）", fontsize=10)
    ax[0].legend(frameon=False, fontsize=8)
    ax[1].bar(Y["year"].astype(str), Y["net_s0"], color="#2a78d6", width=0.38, align="edge", label="コストなし")
    ax[1].bar(Y["year"].astype(str), Y["net_s035"], color="#eb6834", width=-0.38, align="edge", label=f"スプレッド {px(MAIN_SPREAD)}")
    ax[1].axhline(0, color="#bbb", lw=0.8)
    ax[1].set_ylabel("Net R（RR 1:1、1件あたり）")
    ax[1].set_title("年ごとの成績：コストの有無", fontsize=10)
    ax[1].legend(frameon=False, fontsize=8)
    for a in ax:
        a.grid(color="#eee")
        a.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(OUT / "paths_and_cost.png")


if __name__ == "__main__":
    main()
