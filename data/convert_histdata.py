"""HistData.com の1分足（Generic ASCII、DAT_ASCII_<銘柄>_M1_<年または年月>.csv）を、このリポジトリの標準形式（列形式のJSON）に変換する。

取得（Python）:
    pip install histdata
    from histdata import download_hist_data as dl
    from histdata.api import Platform as P, TimeFrame as TF
    dl(year='2015', pair='spxusd', platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)            # 過去の年は1年ずつ
    dl(year='2026', month='1', pair='spxusd', platform=P.GENERIC_ASCII, time_frame=TF.ONE_MINUTE)  # 今年は月ごと

変換（zip を展開した CSV をまとめて渡す）:
    python3 data/convert_histdata.py <CSV...> --symbol SPXUSD --split 2025-01-01
    → data/ohlcv-1m-histdata/SPXUSD_2015-2024.json.gz（split より前）と SPXUSD.json.gz（split 以降）
    → data/ohlcv-1h-histdata/SPXUSD.json（1分足から組み立てた 1h 足）、data/ohlcv-5m-histdata/SPXUSD.json.gz（5分足、2026-11-25 追加）

CSV の行: "YYYYMMDD HHMMSS;始値;高値;安値;終値;出来高"。出来高は常に 0。
時刻：HistData の説明では「夏時間なしの EST」だが、SPXUSD は**UTC−5、夏時間のあいだは UTC−4**で、夏時間の切り替えは**欧州の日付**
（3月と10月の最終日曜）だった（2026-11-25 の確認。OANDA の SPX500USD の 1h 足と、足の中の値動きの相関を週ごとに比べた。
米国の切り替え日（3月第2日曜・11月第1日曜）とのあいだの週だけ、そう読まないと1時間ずれる）。そこで UTC＝表示の時刻＋5時間 − 欧州の夏時間なら1時間 とする。
1h 足は、UTC の1時間ごとに1分足をまとめる（始値＝最初の足、高値・安値＝最大・最小、終値＝最後の足）。1分足が1本もない時間は作らない。
"""
import argparse
import datetime as dt
import gzip
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def read_csv(paths):
    df = pd.concat([pd.read_csv(p, sep=";", header=None, names=["dt", "o", "h", "l", "c", "v"]) for p in sorted(paths)],
                   ignore_index=True)
    local = pd.to_datetime(df["dt"], format="%Y%m%d %H%M%S")
    guess = (local + pd.Timedelta(hours=5)).dt.tz_localize("UTC")                     # 冬（UTC−5）とみなした UTC
    eu_off = guess.dt.tz_convert("Europe/London").dt.tz_localize(None) - guess.dt.tz_localize(None)  # 欧州の夏時間なら1時間、冬は0
    utc = guess - eu_off
    df["t"] = (utc - pd.Timestamp("1970-01-01", tz="UTC")) // pd.Timedelta(seconds=1)   # 単位（ns・us）によらず秒にする
    df = df.astype({"t": "int64"})
    df = df.sort_values("t", kind="stable").drop_duplicates("t", keep="last").reset_index(drop=True)
    return df


def to_doc(df, symbol, interval):
    bars = {"t": df["t"].astype(int).tolist(), **{k: df[k].astype(float).tolist() for k in "ohlc"},
            "v": [0.0] * len(df)}
    return {"symbol": f"HISTDATA:{symbol}", "interval": interval, "price": "HistData（気配。bid とみなす）",
            "format": "columns", "count": len(df), "bars": bars}


def write(doc, path, gz):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(doc, separators=(",", ":"))
    if gz:
        with gzip.open(path, "wt", compresslevel=9) as f:
            f.write(text)
    else:
        path.write_text(text)
    print(f"{path.relative_to(ROOT)}: {doc['count']:,} 本")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csv", nargs="+")
    ap.add_argument("--symbol", required=True)
    ap.add_argument("--split", default="2025-01-01", help="1分足のファイルを分ける日（XAUUSD・EURUSD と同じく 2015〜2024 と 2025〜）")
    a = ap.parse_args()

    df = read_csv(a.csv)
    for k in "ohlc":
        if not np.isfinite(df[k]).all():
            raise SystemExit("価格に欠けがあります。")
    if ((df["h"] < df[["o", "c"]].max(axis=1)) | (df["l"] > df[["o", "c"]].min(axis=1))).any():
        raise SystemExit("高値・安値と始値・終値が矛盾する足があります。")

    cut = int(dt.datetime.fromisoformat(a.split).replace(tzinfo=dt.timezone.utc).timestamp())
    y0 = dt.datetime.fromtimestamp(int(df["t"].iloc[0]), dt.timezone.utc).year
    y1 = dt.datetime.fromtimestamp(cut - 1, dt.timezone.utc).year
    d1 = ROOT / "data/ohlcv-1m-histdata"
    write(to_doc(df[df["t"] < cut], a.symbol, "1m"), d1 / f"{a.symbol}_{y0}-{y1}.json.gz", True)
    write(to_doc(df[df["t"] >= cut], a.symbol, "1m"), d1 / f"{a.symbol}.json.gz", True)

    m5 = df.assign(k=df["t"] // 300 * 300).groupby("k", sort=True).agg(
        o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last")).reset_index().rename(columns={"k": "t"})
    write(to_doc(m5, a.symbol, "5m"), ROOT / f"data/ohlcv-5m-histdata/{a.symbol}.json.gz", True)

    hr = df.assign(hk=df["t"] // 3600 * 3600).groupby("hk", sort=True).agg(
        o=("o", "first"), h=("h", "max"), l=("l", "min"), c=("c", "last")).reset_index().rename(columns={"hk": "t"})
    write(to_doc(hr, a.symbol, "1h"), ROOT / f"data/ohlcv-1h-histdata/{a.symbol}.json", False)


if __name__ == "__main__":
    main()
