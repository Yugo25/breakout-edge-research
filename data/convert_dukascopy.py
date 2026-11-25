"""dukascopy-node が出力したCSVを、このリポジトリの標準形式（列形式のJSON）に変換する。

取得（Mac / Linux / Windows、Node.js が必要）:
    npx dukascopy-node -i xauusd -from 2015-01-01 -to 2026-11-01 -t h1 -f csv -v -dir ~/Downloads/dukascopy

変換:
    python3 data/convert_dukascopy.py <CSV> --symbol XAUUSD
    → data/ohlcv-1h-dukascopy/XAUUSD.json
    5分足（-t m5 で取得）: python3 data/convert_dukascopy.py <CSV> --symbol XAUUSD --interval 5m
    → data/ohlcv-5m-dukascopy/XAUUSD.json.gz
    1分足（-t m1 で取得）: --interval 1m → data/ohlcv-1m-dukascopy/<銘柄>.json.gz

CSVの列: timestamp（UTC・ミリ秒）, open, high, low, close, volume。価格は bid。
"""
import argparse
import csv
import gzip
import json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--interval", default="1h", help="足の長さ（1h / 5m / 1m）。5m・1m のときは出力先と gzip が既定で切り替わる")
    ap.add_argument("--out-dir", default=None)
    a = ap.parse_args()
    gz = a.interval in ("5m", "1m")
    if a.out_dir is None:
        a.out_dir = f"data/ohlcv-{a.interval}-dukascopy"

    bars = {k: [] for k in "tohlcv"}
    with open(a.csv, newline="") as f:
        for r in csv.DictReader(f):
            bars["t"].append(int(r["timestamp"]) // 1000)
            for k, col in zip("ohlcv", ("open", "high", "low", "close", "volume")):
                bars[k].append(float(r[col]))

    t = bars["t"]
    if any(b <= a_ for a_, b in zip(t, t[1:])):
        raise SystemExit("時刻が昇順でないか、重複があります。")

    out = Path(a.out_dir) / (f"{a.symbol}.json.gz" if gz else f"{a.symbol}.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc = {"symbol": f"DUKASCOPY:{a.symbol}", "interval": a.interval, "price": "bid",
           "format": "columns", "count": len(t), "bars": bars}
    text = json.dumps(doc, separators=(",", ":"))
    if gz:
        with gzip.open(out, "wt", compresslevel=9) as f:
            f.write(text)
    else:
        out.write_text(text)
    print(f"{out}: {len(t):,} 本")


if __name__ == "__main__":
    main()
