"""dukascopy-node が出力したCSVを、このリポジトリの標準形式（列形式のJSON）に変換する。

取得（Mac / Linux / Windows、Node.js が必要）:
    npx dukascopy-node -i xauusd -from 2015-01-01 -to 2026-11-01 -t h1 -f csv -v -dir ~/Downloads/dukascopy

変換:
    python3 data/convert_dukascopy.py <CSV> --symbol XAUUSD
    → data/ohlcv-1h-dukascopy/XAUUSD.json

CSVの列: timestamp（UTC・ミリ秒）, open, high, low, close, volume。価格は bid。
"""
import argparse
import csv
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--out-dir", default="data/ohlcv-1h-dukascopy")
    a = ap.parse_args()

    bars = {k: [] for k in "tohlcv"}
    with open(a.csv, newline="") as f:
        for r in csv.DictReader(f):
            bars["t"].append(int(r["timestamp"]) // 1000)
            for k, col in zip("ohlcv", ("open", "high", "low", "close", "volume")):
                bars[k].append(float(r[col]))

    t = bars["t"]
    if any(b <= a_ for a_, b in zip(t, t[1:])):
        raise SystemExit("時刻が昇順でないか、重複があります。")

    out = Path(a.out_dir) / f"{a.symbol}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"symbol": f"DUKASCOPY:{a.symbol}", "interval": "1h", "price": "bid",
           "format": "columns", "count": len(t), "bars": bars}
    out.write_text(json.dumps(doc, separators=(",", ":")))
    print(f"{out}: {len(t):,} 本")


if __name__ == "__main__":
    main()
