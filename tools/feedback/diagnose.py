"""indicator へのフィードバック（「なぜ検出しない／する」）を、研究の実装（aoi.py）で再現して調べる。

使い方: python3 tools/feedback/diagnose.py 銘柄 開始(UTC, YYYY-MM-DDTHH) [追加の足のJSON]
  例: python3 tools/feedback/diagnose.py SPX500USD 2026-11-05T14 studies/06-aoi-v8-detection/feedback/data/SPX500USD_1h_2026-11-05_2026-11-09.json
data/ohlcv-oanda-2026-11/ の1h足に、追加の足（列形式 t/o/h/l/c、TradingView OANDA から取得）を足して使う。
開始以降の足・反応・ブレイク事象を、トロント時間で表示する。最後の足は形成中のことがある。
"""
import datetime as dt
import gzip
import json
import sys
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from breakout.aoi import PARAMS_V7 as P, detect_events  # noqa: E402

TZ = ZoneInfo("America/Toronto")


def load(sym, extra=None):
    srcs = [json.loads(gzip.open(ROOT / f"data/ohlcv-oanda-2026-11/{sym}_1h.json.gz").read())["bars"]]
    if extra:
        srcs.append(json.load(open(extra)))
    bars = {}
    for s in srcs:
        for t, o, h, l, c in zip(s["t"], s["o"], s["h"], s["l"], s["c"]):
            bars[t] = dict(t=t, o=o, h=h, l=l, c=c, v=0)
    return [bars[t] for t in sorted(bars)]


def main():
    sym, start = sys.argv[1], dt.datetime.strptime(sys.argv[2], "%Y-%m-%dT%H").replace(tzinfo=dt.timezone.utc)
    bars = load(sym, sys.argv[3] if len(sys.argv) > 3 else None)
    ts = lambda i: dt.datetime.fromtimestamp(bars[i]["t"], TZ).strftime("%m-%d %H:%M")  # noqa: E731
    events, atr, rx = detect_events(bars, P)
    s0 = next(i for i, x in enumerate(bars) if x["t"] >= start.timestamp())
    print(f"{sym}  検出 第7版  足 {s0}〜{len(bars) - 1}（トロント時間）\n\n足")
    for i in range(s0, len(bars)):
        x = bars[i]
        print(f"  {i} {ts(i)}  o{x['o']} h{x['h']} l{x['l']} c{x['c']}  ATR {atr[i]:.5g}")
    print("\n反応（高値 H・安値 L）")
    for r in rx:
        if r["bar"] >= s0:
            print(f"  {r['kind']} 足{r['bar']} {ts(r['bar'])} 価格 {r['price']} 実体の端 {r['body']}  確定 {ts(r['conf'])}")
    print("\nブレイク事象")
    for e in events:
        if e["b"] >= s0:
            print(f"  足{e['b']} {ts(e['b'])} {e['dir']} 帯 {e['zone_bot']}〜{e['zone_top']} 反応{e['n_react']} 形成{e['formation']}")


if __name__ == "__main__":
    main()
