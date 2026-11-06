"""RP-001 段階1：事象テーブルを作る。

検出した事象（stats/rp001/aoi_events.json）に、AOI・ブレイク足・共変量の変数と、売買の成果を加える。
成果は探索期間の事象だけ計算する。確認期間・保留期間の成果は、事前登録するまで計算しない（空欄）。

使い方: python3 stats/rp001/build_table.py      # → stats/rp001/events_table.csv
"""
import csv
import datetime as dt
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
sys.path.insert(0, str(ROOT / "stats"))
sys.path.insert(0, str(HERE))
from build_events import atr_series, load  # noqa: E402
from outcomes import trade_for  # noqa: E402

SPREADS = (0.25, 0.35, 0.50)     # 主は 0.35 ドル。0.25 と 0.50 は感度分析
MAIN_SPREAD = 0.35
SL_EXTRA_ATR = 0.05
HORIZON = 20
ATR_LEVEL_LOOK = 100             # ATR水準 = 今の ATR(14) ÷ 直前100本の ATR(14) の平均
OUTCOME_SPLITS = {"explore"}     # 成果を計算してよい区分（事前登録前は探索期間だけ）
NY = ZoneInfo("America/New_York")


def session_of(ts):
    """NY時間で5区分。"""
    h = dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).hour
    if 17 <= h < 20:
        return "1_ny_close"     # NYクローズ後
    if h >= 20 or h < 3:
        return "2_asia"
    if h < 8:
        return "3_london"
    if h < 12:
        return "4_ny_am"        # NY前半・ロンドン重複
    return "5_ny_pm"


def breakbar(x, d, edge, A):
    """ブレイク足の3指標（買いの向きにそろえる）。"""
    rng = x["h"] - x["l"]
    wick = (x["h"] - max(x["o"], x["c"])) if d == 1 else (min(x["o"], x["c"]) - x["l"])
    return dict(bb_body_atr=abs(x["c"] - x["o"]) / A,
                bb_wick_ratio=(wick / rng) if rng > 0 else 0.0,
                bb_penetration_atr=d * (x["c"] - edge) / A)


def main():
    bars = load(ROOT / "data/ohlcv-1h-dukascopy/XAUUSD.json")
    atr = atr_series(bars, 14)
    events = json.loads((HERE / "aoi_events.json").read_text())["events"]
    rows = []
    for e in events:
        b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        prev = [a for a in atr[max(0, b - 1 - ATR_LEVEL_LOOK):b - 1] if a]
        ts = bars[b]["t"]
        row = dict(
            b=b, time_utc=e["time_utc"], date=e["time_utc"][:10], year=int(e["time_utc"][:4]),
            dir=e["dir"], split=e["split"], chain=int(e["chain"]),
            session=session_of(ts), weekday=dt.datetime.fromtimestamp(ts, dt.timezone.utc).astimezone(NY).weekday(),
            atr=A, atr_level=A / (sum(prev) / len(prev)) if prev else None,
            zone_top=e["zone_top"], zone_bot=e["zone_bot"], zone_price=e["zone_price"],
            # AOI
            n_react=e["n_react"], density_atr=e["density_atr"], n_touch=e["n_touch"], n_overshoot=e["n_overshoot"],
            formation=e["formation"], stronger_above=int(e["stronger_above"]),
            near_extreme_atr=e["near_extreme_atr"], near_close_atr=e["near_close_atr"],
        )
        row.update(breakbar(bars[b], d, edge, A))
        if e["split"] in OUTCOME_SPLITS:
            for sp in SPREADS:
                o = trade_for(bars, b, d, A, sp, SL_EXTRA_ATR, HORIZON)
                tag = f"_{int(round(sp * 100)):03d}"
                row["risk_atr" + tag] = o["risk_atr"]
                row["hit1R" + tag] = o["hit1R"]
                row["hit2R_given_1R" + tag] = o["hit2R"] if o["hit1R"] else None
                row["net_tp1" + tag] = o["net_tp1"]
                row["net_tp2" + tag] = o["net_tp2"]
                if sp == MAIN_SPREAD:
                    row.update(reach_r=o["reach_r"], adverse_r=o["adverse_r"], bars_to_1r=o["bars_to_1r"])
        rows.append(row)

    cols = []
    for r in rows:
        cols += [k for k in r if k not in cols]
    out = HERE / "events_table.csv"
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    n_out = sum("hit1R_035" in r for r in rows)
    print(f"{out}: {len(rows)}件（成果を計算したのは探索期間の {n_out}件だけ）")


if __name__ == "__main__":
    main()
