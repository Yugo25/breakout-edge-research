"""RP-001 v0.7：伸び（ext）の成果と、v0.7 で加える変数のテーブルを作る。

使い方: python3 studies/01-rp001-aoi-breakbar-sem/pipeline/build_ext_table.py   （先に detect_aoi.py・build_table.py を実行）
出力:   work/rp001/ext_table.csv

成果は探索期間（観測24本で区分を判定し直したもの）の事象だけ計算する（OUTCOME_SPLITS）。
定義：docs/algorithms/outcome-rules.md §3、docs/algorithms/features.md §3.2。
"""
import json
import math

import pandas as pd
from common import EVENTS, MAIN_SPREAD, OUTCOME_SPLITS, SL_EXTRA_ATR, TABLE, WORK

from breakout.data import load_bars
from breakout.features import atr_window, core_density
from breakout.outcomes import extension_for
from breakout.splits import split_of

EXT_HORIZON = 24                 # 観測の上限（1日。決定の記録 No. 32）
OUT = WORK / "ext_table.csv"
KEEP = ["b", "date", "year", "dir", "chain", "session", "atr_level", "n_react", "n_touch", "density_atr",
        "t_reject_close", "t_dwell", "t_wick", "bb_body_atr", "bb_wick_ratio", "bb_penetration_atr", "formation"]


def main():
    bars = load_bars()
    ev = {e["b"]: e for e in json.loads(EVENTS.read_text())["events"]}
    base = pd.read_csv(TABLE)[KEEP]
    rows = []
    for r in base.itertuples(index=False):
        e = ev[r.b]
        d = 1 if e["dir"] == "long" else -1
        split24 = split_of(bars, r.b, EXT_HORIZON)
        a_f = atr_window(bars, e["first_react"], r.b - 1)
        row = r._asdict()
        row.update(split24=split24, a_f=a_f, quiet=math.log(a_f / e["atr"]),
                   dens_core=core_density(e["reactions"], e["zone_bot"], e["zone_top"], e["atr"]))
        if split24 in OUTCOME_SPLITS:
            kw = dict(spread=MAIN_SPREAD, sl_extra_atr=SL_EXTRA_ATR, horizon=EXT_HORIZON)
            main_ = extension_for(bars, r.b, d, e["atr"], a_f, **kw)
            fx = extension_for(bars, r.b, d, e["atr"], a_f, fixed_denial=1.0, **kw)
            a14 = extension_for(bars, r.b, d, e["atr"], e["atr"], **kw)
            if main_ and fx and a14:
                row.update(main_)
                row.update({k + "_fx": v for k, v in fx.items()})
                row.update({k + "_a14": v for k, v in a14.items()})
        rows.append(row)
    t = pd.DataFrame(rows)
    t.to_csv(OUT, index=False, float_format="%.6g")
    ex = t[t["split24"] == "explore"]
    print(f"{OUT}: {len(t)}件（探索期間 {len(ex)}件、うち成果あり {ex['ext'].notna().sum()}件）")


if __name__ == "__main__":
    main()
