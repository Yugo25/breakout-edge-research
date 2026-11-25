"""RP-004 段階2：第7版の事象の形の点数と成果のテーブル（探索期間のみ。OUTCOME_SPLITS）。

使い方: python3 studies/04-rp004-break-quality/pipeline/build_table.py   （先に stage0_detect.py を実行）
出力:   work/rp004/table.csv（1行 = 1事象）

成果：fx_win（±1×ATR(形成期間) の先着、24本、スプレッド 0.35ドル）と、ランダムな値動きの目安 rw = (A_f − スプレッド)/(2·A_f)。
層N（第6版にない帯）の目印 layer_n も付ける。
"""
import json

import pandas as pd
from common import EVENTS, EXT_HORIZON, OUTCOME_SPLITS, ROOT, WORK

from breakout.data import load_bars
from breakout.features import atr_window, break_quality
from breakout.outcomes import extension_for

SPREAD = 0.35
SL_EXTRA_ATR = 0.05


def main():
    bars = load_bars()
    events = json.loads(EVENTS.read_text())["events"]
    v6 = json.loads((ROOT / "work/rp001/aoi_events.json").read_text())["events"]
    z6 = {(e["dir"], e["zone_top"], e["zone_bot"]) for e in v6}
    rows = []
    for e in events:
        if e["split"] not in OUTCOME_SPLITS:
            continue
        b, d, A = e["b"], (1 if e["dir"] == "long" else -1), e["atr"]
        q = break_quality(bars[b], d, A, e["zone_price"])
        a_f = atr_window(bars, e["first_react"], b - 1)
        fx = extension_for(bars, b, d, A, a_f, SPREAD, SL_EXTRA_ATR, EXT_HORIZON, fixed_denial=1.0)
        if q is None or fx is None:
            continue
        rows.append(dict(b=b, date=e["time_utc"][:10], year=int(e["time_utc"][:4]), dir=e["dir"], split=e["split"],
                         score=q["score"], ratio=q["ratio"], body_atr=q["body_atr"], pen_mid=q["pen_mid"],
                         atr=A, a_f=a_f, fx_win=int(fx["ext_hit1"]), rw=(a_f - SPREAD) / (2 * a_f),
                         layer_n=int((e["dir"], e["zone_top"], e["zone_bot"]) not in z6)))
    t = pd.DataFrame(rows)
    t.to_csv(WORK / "table.csv", index=False, float_format="%.6g")
    print(f"{len(t)}件（{', '.join(sorted(OUTCOME_SPLITS))}）")


if __name__ == "__main__":
    main()
