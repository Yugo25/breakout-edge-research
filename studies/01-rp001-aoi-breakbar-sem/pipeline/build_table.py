"""RP-001 手順2：事象テーブルを作る。

検出した事象に、AOI・ブレイク足・共変量の変数と、売買の成果を加える。
成果は探索期間の事象だけ計算する。確認期間・保留期間の成果は、事前登録するまで計算しない（空欄）。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/build_table.py
出力:   work/rp001/events_table.csv
"""
import csv
import json

from common import EVENTS, HORIZON, MAIN_SPREAD, OUTCOME_SPLITS, SL_EXTRA_ATR, SPREADS, TABLE

from breakout.data import atr_series, load_bars
from breakout.features import atr_level, breakbar, session_of, touch_features, weekday_ny
from breakout.outcomes import trade_for


def main():
    bars = load_bars()
    atr = atr_series(bars, 14)
    events = json.loads(EVENTS.read_text())["events"]
    rows = []
    for e in events:
        b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
        edge = e["zone_top"] if d == 1 else e["zone_bot"]
        ts = bars[b]["t"]
        row = dict(
            b=b, time_utc=e["time_utc"], date=e["time_utc"][:10], year=int(e["time_utc"][:4]),
            dir=e["dir"], split=e["split"], chain=int(e["chain"]),
            session=session_of(ts), weekday=weekday_ny(ts), atr=A, atr_level=atr_level(atr, b),
            zone_top=e["zone_top"], zone_bot=e["zone_bot"], zone_price=e["zone_price"],
            n_react=e["n_react"], density_atr=e["density_atr"], n_touch=e["n_touch"], n_overshoot=e["n_overshoot"],
            formation=e["formation"], stronger_above=int(e["stronger_above"]),
            near_extreme_atr=e["near_extreme_atr"], near_close_atr=e["near_close_atr"],
        )
        row.update(touch_features(bars, e["touch_bars"], d, e["zone_top"], e["zone_bot"]))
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
    with open(TABLE, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"{TABLE}: {len(rows)}件（成果を計算したのは探索期間の {sum('hit1R_035' in r for r in rows)}件だけ）")


if __name__ == "__main__":
    main()
