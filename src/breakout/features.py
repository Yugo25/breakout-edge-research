"""ブレイク足の指標と共変量。仕様は docs/algorithms/features.md。"""
import datetime as dt
import math
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")
ATR_LEVEL_LOOK = 100      # ATR水準 = 今の ATR(14) ÷ 直前100本の ATR(14) の平均


def session_of(ts):
    """NY時間の時刻で5区分。"""
    h = dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).hour
    if 17 <= h < 20:
        return "1_ny_close"      # NYクローズ後
    if h >= 20 or h < 3:
        return "2_asia"
    if h < 8:
        return "3_london"
    if h < 12:
        return "4_ny_am"         # NY前半・ロンドン重複
    return "5_ny_pm"


def weekday_ny(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).weekday()


def atr_level(atr, b):
    """ブレイク足 b の判定時点（b-1）の ATR を、その前 ATR_LEVEL_LOOK 本の平均で割った値。"""
    prev = [a for a in atr[max(0, b - 1 - ATR_LEVEL_LOOK):b - 1] if a]
    return atr[b - 1] / (sum(prev) / len(prev)) if prev else None


def touch_features(bars, touch_bars, d, zone_top, zone_bot):
    """AOIの第3指標の候補（docs/algorithms/features.md §3.1）。買いの向きで書き、売りは上下を反転する。

    t_reject_close 接触した足のうち、終値が価格帯の手前（買いなら下端より下）で確定した割合
    t_dwell        接触した足が連続する区間の平均の長さ（本）
    t_wick         接触した足の、価格帯側のヒゲ ÷ 足全体の値幅 の平均（値幅0の足は除く）
    """
    if not touch_bars:
        return dict(t_reject_close=None, t_dwell=None, t_wick=None)
    near = zone_bot if d == 1 else zone_top
    reject = [bars[q]["c"] < near if d == 1 else bars[q]["c"] > near for q in touch_bars]
    runs, run = [], 1
    for prev, q in zip(touch_bars, touch_bars[1:]):
        if q == prev + 1:
            run += 1
        else:
            runs.append(run)
            run = 1
    runs.append(run)
    wicks = []
    for q in touch_bars:
        x = bars[q]
        rng = x["h"] - x["l"]
        if rng > 0:
            w = (x["h"] - max(x["o"], x["c"])) if d == 1 else (min(x["o"], x["c"]) - x["l"])
            wicks.append(w / rng)
    return dict(t_reject_close=sum(reject) / len(reject), t_dwell=sum(runs) / len(runs),
                t_wick=(sum(wicks) / len(wicks)) if wicks else None)


def atr_window(bars, start, end):
    """足 start〜end（両端を含む）の真の値幅の平均。ATR(形成時間) に使う（features.md §3.2）。"""
    trs = []
    for i in range(max(start, 1), end + 1):
        p, x = bars[i - 1], bars[i]
        trs.append(max(x["h"] - x["l"], abs(x["h"] - p["c"]), abs(x["l"] - p["c"])))
    return sum(trs) / len(trs) if trs else None


def core_density(reactions, zone_bot, zone_top, A):
    """価格帯の内側の反応だけの価格の標準偏差 ÷ ATR(14)（features.md §3.2）。"""
    p = [r["price"] for r in reactions if zone_bot <= r["price"] <= zone_top]
    if len(p) < 2:
        return None
    m = sum(p) / len(p)
    return (sum((x - m) ** 2 for x in p) / len(p)) ** 0.5 / A


def bar_shape(x, d, A):
    """ブレイク足の形（RP-002 §4）。買いの向きで書き、売りは上下を反転する。

    wick_brk : ブレイク方向のヒゲ ÷ 値幅（買いなら上ヒゲ、売りなら下ヒゲ）
    wick_opp : 反対側のヒゲ ÷ 値幅
    body_r   : 実体 ÷ 値幅（wick_brk + wick_opp + body_r = 1）
    size     : 値幅 ÷ ATR(14)
    against  : 実体の向きがブレイクと逆（買いのブレイクで陰線）なら1
    値幅が0の足は None を返す。
    """
    rng = x["h"] - x["l"]
    if rng <= 0:
        return None
    top, bot = max(x["o"], x["c"]), min(x["o"], x["c"])
    up, lo = x["h"] - top, bot - x["l"]
    wb, wo = (up, lo) if d == 1 else (lo, up)
    return dict(wick_brk=wb / rng, wick_opp=wo / rng, body_r=(top - bot) / rng, size=rng / A,
                against=int((x["c"] - x["o"]) * d < 0))


def breakbar(x, d, edge, A):
    """ブレイク足の3指標（買いの向きにそろえる）。edge はブレイクしたAOIの端。

    bb_body_atr        実体の大きさ ÷ ATR
    bb_wick_ratio      ブレイク方向側のヒゲ（買いなら上ヒゲ）÷ 足全体の値幅
    bb_penetration_atr （終値 − AOIの端）÷ ATR
    """
    rng = x["h"] - x["l"]
    wick = (x["h"] - max(x["o"], x["c"])) if d == 1 else (min(x["o"], x["c"]) - x["l"])
    return dict(bb_body_atr=abs(x["c"] - x["o"]) / A,
                bb_wick_ratio=(wick / rng) if rng > 0 else 0.0,
                bb_penetration_atr=d * (x["c"] - edge) / A)


# RP-004 §4.8：ブレイク足の形の点数。重みは本人の判断（続伸する形のすり合わせ 第1〜5回の初見140件）から決めた。
# 成果のデータは使っていない。再計算：studies/04-rp004-break-quality/pipeline/fit_quality_score.py → studies/04-rp004-break-quality/results/quality_score.json
QUALITY_COEF = dict(const=-0.56, log_ratio=1.516, log_body_atr=-0.524)
QUALITY_FLOOR = 0.02


def break_quality(x, d, A, zone_price):
    """ブレイク足 x の形の点数（本人が「続伸しない形」と判断する確率の推定。0〜1、大きいほど続伸しない形）。

    比 = ブレイク方向のヒゲ（ATR）÷ AOIの価格からの終値の抜け幅（ATR）。実体 = |終値 − 始値|（ATR）。
    logit = const + log_ratio·log(max(比, 0.02)) + log_body_atr·log(max(実体, 0.02))。抜け幅が0以下なら None。
    """
    s = bar_shape(x, d, A)
    pen = (x["c"] - zone_price) * d / A
    if s is None or pen <= 0:
        return None
    ratio = s["wick_brk"] * s["size"] / pen
    body = s["body_r"] * s["size"]
    z = (QUALITY_COEF["const"] + QUALITY_COEF["log_ratio"] * math.log(max(ratio, QUALITY_FLOOR))
         + QUALITY_COEF["log_body_atr"] * math.log(max(body, QUALITY_FLOOR)))
    return dict(ratio=ratio, body_atr=body, pen_mid=pen, score=1 / (1 + math.exp(-z)))
