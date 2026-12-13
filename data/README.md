# データ

> **Price data is not included in this repository.** The providers' terms (Dukascopy, HistData.com, TradingView) do not allow redistribution. Run `bash data/fetch_data.sh` to download and convert the Dukascopy files, follow the printed steps for HistData, and check the result with `(cd data && sha256sum -c SHA256SUMS)`. Without the data, `python3 -m pytest` still runs: tests that need price files are skipped. The trader's personal trade records (`trades-*.csv`) are also kept private; the trade-journal study (05) publishes only its aggregated report.
>
> **価格データはこのリポジトリに含めていない**（提供元の規約で再配布できない）。`bash data/fetch_data.sh` で取得・変換し、`SHA256SUMS` で研究に使ったファイルと同じか確かめる。本人の実トレード記録（`trades-*.csv`）も非公開。

価格データは1h足（`ohlcv-oanda-2026-11/` と `ohlcv-5m-dukascopy/` は5分足も）・UTC。各JSONは列形式（`bars.t` がUNIX秒、`bars.o/h/l/c/v` が四本値と出来高）。

| フォルダ | 提供元 | 価格 | 銘柄・期間 | 用途 |
|---|---|---|---|---|
| `ohlcv-1h-dukascopy/` | Dukascopy | bid | XAUUSD：2015-01-01〜2026-10-30（70,062本） | RP-001 の標準データ |
| 同上 | Dukascopy | bid | EURUSD：2015-01-01〜2026-10-30（73,758本）。2026-11-10 追加。OANDA（2026-07〜11 の2,109本）と時刻が一致し、終値の差は中央値 0.2pips・95パーセンタイル 1.0pips | 第8.4版の候補の検証（`studies/06-aoi-v8-detection/pipeline/diagnose_v84.py EURUSD`・`level_test.py EURUSD`） |
| `ohlcv-1h-oanda/` | TradingView（OANDAフィード） | — | 14銘柄。指数4銘柄・金は 2025-01〜、FX8銘柄・BTCは 2026-01〜、いずれも 2026-10-28 まで | 第1回探索分析・箱の2要素モデル。RP-001 では照合用 |
| `ohlcv-5m-dukascopy/` | Dukascopy | bid | 5分足。XAUUSD：2015-01-01〜2026-10-30（838,710本）、EURUSD：同期間（884,887本）。gzip した列形式のJSON。2026-11-10 追加 | 執行足としての検証（`studies/06-aoi-v8-detection/pipeline/exec_5m.py`） |
| `ohlcv-1h/` | TradingView（フィード混在） | — | 14銘柄、2026-07-15〜10-23 | 初期の分析用 |
| `ohlcv-oanda-2026-11/` | TradingView（OANDAフィード） | — | 17銘柄。1h は 2026-07-01〜11-06、5分足は 2026-10-11〜11-06（取得できる最も古い日）。gzip した列形式のJSON | 実トレード記録の分析（`studies/05-trade-journal/pipeline/`） |
| `trades-2026-10.csv` | 手動記録 | — | 実トレード23件 | トレード分析 |
| `trades-journal-2026-11.csv` | Notion の記録と画像 | — | 実トレード41件（2026-10-04〜11-05）。エントリー・SL・TP・結果・本人のAOI評価と、画像と OANDA の足で特定したブレイク足の時刻（UTC） | `studies/05-trade-journal/pipeline/` |
| `ohlcv-1h-dukascopy/`、`ohlcv-5m-dukascopy/`、`ohlcv-1m-dukascopy/` | Dukascopy | bid | 日経（`JPNIDXJPY`＝JPN.IDX/JPY）：2026-01-01〜11-16。1h 5,152本、5分足 59,673本、1分足 295,942本。本人が取得した CSV を変換。2026-11-16 追加 | 手法 v1 の検出と、1分足の執行の確認。本人のチャート（Spreadex）とは価格が数十ポイントずれる |
| `ohlcv-1m-dukascopy/` | Dukascopy | bid | 1分足。XAUUSD：2025-01-01〜2026-10-30（649,999本）、EURUSD：同期間（681,823本）。本人が取得した CSV を変換。2026-11-16 追加 | 手法 v1 の1分足での検証用（今後の検証のために保管。まだ集計には使っていない）。2025-01〜2026-04-27 は探索期間、2026-05-01〜08-28 は保留期間、2026-09-01〜10-30 は探索期間 |
| `ohlcv-1m-dukascopy/<銘柄>_2015-2024.json.gz` | Dukascopy | bid | 1分足。XAUUSD：2015-01-01〜2024-12-31（3,541,446本）、EURUSD：同期間（3,727,605本）。本人が取得した CSV（dukascopy-node、2026-11-17）を変換。2026-11-17 追加 | 手法 v1 の1分足での検証。2015〜2022 は探索期間、**2023〜2024 は確認期間（事前登録まで成果を計算しない）**。読み込みは `breakout.data.load_ltf_columns` で、2025年以降のファイルとつなげる |
| `ohlcv-1m-histdata/`、`ohlcv-1h-histdata/` | HistData.com | 気配（bid とみなす） | S&P 500（`SPXUSD`）：1分足 2015-01-01〜2026-10-30（2015〜2024 が 3,039,802本、2025年以降が 624,273本）。1h 足（69,339本）は1分足から組み立てた。本人が `histdata`（Python）で取得。2026-11-25 追加 | 手法 v1 の S&P での検証。Dukascopy は 403 で取れなかった（下の節）。2023〜2024 は確認期間（事前登録まで成果を計算しない）。読み込みは `breakout.data`（`data_src`・`h1_path`・`load_ltf_columns`）が提供元を選ぶ |

## Dukascopy データの取得と変換

```bash
# 取得（Node.js が必要。数分かかる）
npx dukascopy-node -i xauusd -from 2015-01-01 -to 2026-11-01 -t h1 -f csv -v -dir ~/Downloads/dukascopy

# このリポジトリの形式に変換
python3 data/convert_dukascopy.py ~/Downloads/dukascopy/<CSVファイル名> --symbol XAUUSD
```

## Dukascopy と OANDA の照合（XAUUSD、2025-01〜2026-10）

| 項目 | 結果 |
|---|---|
| 時刻 | OANDAの10,789本のうち10,787本が同じ時刻に存在。1時間ずらすと一致しなくなるので、どちらもUTC |
| 終値の差 | 中央値0.31ドル、95パーセンタイル0.75ドル（足の値幅の中央値は12.5ドル）。Dukascopyがbid、OANDAがそれより少し高い価格 |
| 欠け | 週末、祝日（クリスマス・聖金曜日など）、毎日のメンテナンス休止のみ |
| 四本値の整合性 | 高値・安値と始値・終値の矛盾はなし。始値＝高値＝安値＝終値の足が90本（休場前後の取引の少ない時間） |

## 5分足と1h足の整合（2026-11-10 の確認）

5分足から1h足を組み立てて、`ohlcv-1h-dukascopy/` と四本値を比べた。

| 銘柄 | 比べた1h足 | 不一致 | 内容 |
|---|---|---|---|
| XAUUSD | 69,937本 | 54本（0.08%） | 差の中央値 1.08ドル・最大 7.27ドル。5分足が1〜2本欠けた時間帯。1h足側にあって5分足にない時間が125本（2015〜2017年のみ） |
| EURUSD | 73,758本 | 284本（0.4%） | 差の中央値 1.5pips・最大 57.3pips。5分足が1本しかない時間帯などの欠け |

欠けは全体の1%未満で、5分足の分析では欠けた足をまたぐ約定は飛ばして扱う。

## 1分足と1h足の整合（2026-11-16 の確認）

1分足から1h足を組み立てて、`ohlcv-1h-dukascopy/` と四本値を比べた（重なる期間 2025-01〜2026-10-30）。

| 銘柄 | 比べた1h足 | 不一致 | 内容 |
|---|---|---|---|
| XAUUSD | 10,842本 | 35本（0.32%、差 0.5ドル超） | 最大差 7.27ドル。1分足が欠けた時間帯。欠けは週末・祝日・毎日の休止のみで、足の高値・安値と始値・終値の矛盾はなし |
| EURUSD | 11,410本 | 31本（0.27%、差 5pips超） | 最大差 57.3pips。同様に欠けた時間帯 |

時刻はどちらも UTC で一致している。

1つの分析の中では、提供元を混ぜない。

## 1分足（2015〜2024）と1h足の整合（2026-11-17 の確認）

1分足から1h足を組み立てて、`ohlcv-1h-dukascopy/` と四本値を比べた（`work` の確認スクリプト。2015-01〜2024-12）。

| 銘柄 | 比べた1h足 | 不一致 | 内容 |
|---|---|---|---|
| XAUUSD | 59,095本（1h の 59,220本のうち。1分足のない125時間は 2015〜2017年） | 6本（0.01%、差 0.5ドル超） | 最大差 1.61ドル |
| EURUSD | 62,348本（すべて） | 2本（0.00%、差 5pips超） | 最大差 11.1pips |

どちらも時刻は昇順で重複がなく、四本値の矛盾もない。

## HistData の S&P 500（SPXUSD、2026-11-25）

Dukascopy（`usa500idxusd`）は、dukascopy-node の最新版（1.51.1）でも HTTP 403 で拒まれた（前に取れた XAUUSD の 2015年でも同じだったので、銘柄ではなく取得そのものが止められていた）。そこで HistData.com の1分足を使った。

```bash
pip install histdata   # 取得のコードは data/convert_histdata.py の冒頭
python3 data/convert_histdata.py <展開した CSV...> --symbol SPXUSD
```

| 項目 | 確かめたこと |
|---|---|
| 時刻 | HistData の説明は「夏時間なしの EST」だが、実際は UTC−5、欧州の夏時間（3月・10月の最終日曜）のあいだは UTC−4。OANDA の SPX500USD の 1h 足と、足の中の値動き（終値−始値）の相関を週ごとに比べ、米国の日付で切り替えると、3月第2日曜〜最終日曜と10月最終日曜〜11月第1日曜の週だけ1時間ずれた。欧州の日付にすると 96週の中央値 0.992、最小 0.692（2025-03-31 の週。相互関税の発表前後の、取引の休止をまたぐ足 2〜3本だけが違い、それを除くと 0.995） |
| 足 | OANDA の 10,763本のうち 10,744本が同じ時刻にある。値幅の比の中央値 1.001 |
| 価格の水準 | OANDA より 0〜12ポイント低く、差が3か月ごとに跳ぶ（OANDA が先物の限月を乗り換えるため）。HistData のほうは現物の指数に近く、乗り換えの段差はない |
| 欠け | 2015年は夜間の取引が薄く、1分足が抜ける。毎日の取引の休止（NY 17:00〜18:00 ごろ）と週末は足がない |
| 出来高 | すべて 0（この手法では使わない） |

XAUUSD・EURUSD（Dukascopy）とは提供元が違う。S&P の中では 1h 足も1分足から組み立て、提供元を混ぜない。
