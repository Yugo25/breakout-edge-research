"""ブレイク足の指標と共変量。仕様は docs/algorithms/features.md。"""
import datetime as dt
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
