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
