"""RP-003：変種ごとの事象と成果のテーブル（学習用 2015〜2022年のみ）。

使い方: python3 studies/03-rp003-break-confirmation/pipeline/build_table.py   （先に detect_variants.py を実行）
出力:   work/rp003/variants.csv（1行 = 1変種 × 1事象）

変種：k{k}_inner（抜け幅の下限 k）と k{k}_outer（そのうち終値がヒゲのいちばん外側の線も越えたもの）。
成果：fx_win（±1×ATR(形成時間) の先着、24本）、hit1R・net_tp1（SL はブレイク足の外、20本）。
"""
import json

import pandas as pd
from common import EXT_HORIZON, KS, SL_EXTRA_ATR, SPREAD, TRADE_HORIZON, TRAIN_YEARS, WORK, events_path

from breakout.data import load_bars
from breakout.features import atr_window
from breakout.outcomes import extension_for, trade_for
from breakout.splits import split_of


def main():
    bars = load_bars()
    rows = []
    for k in KS:
        for e in json.loads(events_path(k).read_text())["events"]:
            b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
            year = int(e["time_utc"][:4])
            if year not in TRAIN_YEARS or split_of(bars, b, EXT_HORIZON) != "explore":
                continue
            a_f = atr_window(bars, e["first_react"], b - 1)
            fx = extension_for(bars, b, d, A, a_f, SPREAD, SL_EXTRA_ATR, EXT_HORIZON, fixed_denial=1.0)
            tr = trade_for(bars, b, d, A, SPREAD, SL_EXTRA_ATR, TRADE_HORIZON)
            c = bars[b]["c"]
            edge = e["zone_top"] if d == 1 else e["zone_bot"]
            prices = [r["price"] for r in e["reactions"]]
            outer = max(prices) if d == 1 else min(prices)
            base = dict(k=k, b=b, date=e["time_utc"][:10], year=year, dir=e["dir"], zone_top=e["zone_top"],
                        zone_bot=e["zone_bot"], first_react=e["first_react"], atr=A, a_f=a_f,
                        pen_atr=(c - edge) * d / A, outer_gap_atr=(c - outer) * d / A, n_react=e["n_react"],
                        fx_win=int(fx["ext_hit1"]), fx_lose=int(fx["ext_hit1"] == 0 and fx["denied"] == 1),
                        hit1R=int(tr["hit1R"]), net_tp1=tr["net_tp1"], risk_atr=tr["risk_atr"])
            rows.append(dict(base, variant=f"k{k}_inner"))
            if (c - outer) * d > 0:
                rows.append(dict(base, variant=f"k{k}_outer"))
    t = pd.DataFrame(rows)
    t.to_csv(WORK / "variants.csv", index=False, float_format="%.6g")
    print(t.groupby("variant").size().to_string())


if __name__ == "__main__":
    main()
