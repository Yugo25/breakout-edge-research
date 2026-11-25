"""RP-002：ブレイク足の形と成果のテーブル（学習用 2015〜2022年のみ）。

使い方: python3 studies/02-rp002-breakbar-shape/pipeline/build_table.py
出力:   work/rp002/shape_table.csv

成果（RP-002 §3）：
  fx_win  … +1×ATR(形成時間) が −1×ATR(形成時間) より先（24本以内）なら1（RP-001 v0.7 の ext_hit1_fx）
  fx_kind … win（+1 が先）／lose（−1 が先）／none（24本以内にどちらにも届かない）
  ext_hit1 … ブレイク足否定より先に +1×ATR(形成時間)（副次的な成果）、dist は否定までの距離
"""
import json

import pandas as pd
from common import RP001_EVENTS, RP001_EXT, TABLE, TRAIN_YEARS

from breakout.data import load_bars
from breakout.features import bar_shape


def main():
    bars = load_bars()
    ev = {e["b"]: e for e in json.loads(RP001_EVENTS.read_text())["events"]}
    t = pd.read_csv(RP001_EXT)
    t = t[(t["split24"] == "explore") & t["year"].isin(TRAIN_YEARS)].copy()
    assert t["year"].max() <= 2022, "内部確認用の事象が混ざっている"
    rows = []
    for r in t.itertuples(index=False):
        e = ev[r.b]
        d = 1 if e["dir"] == "long" else -1
        shp = bar_shape(bars[r.b], d, e["atr"])
        assert shp is not None
        win, lose = int(r.ext_hit1_fx), int(r.ext_hit1_fx == 0 and r.denied_fx == 1)
        rows.append(dict(b=r.b, date=r.date, year=r.year, dir=r.dir, session=r.session, chain=int(r.chain),
                         atr_level=r.atr_level, quiet=r.quiet, a_f=r.a_f, **shp,
                         fx_win=win, fx_kind="win" if win else ("lose" if lose else "none"),
                         ext_hit1=int(r.ext_hit1), dist=r.dist))
    out = pd.DataFrame(rows)
    out.to_csv(TABLE, index=False, float_format="%.6g")
    print(f"{TABLE}: {len(out)}件（買い {sum(out['dir'] == 'long')}・売り {sum(out['dir'] == 'short')}）")


if __name__ == "__main__":
    main()
