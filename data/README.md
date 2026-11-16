# データ

価格データは1h足（`ohlcv-oanda-2026-11/` と `ohlcv-5m-dukascopy/` は5分足も）・UTC。各JSONは列形式（`bars.t` がUNIX秒、`bars.o/h/l/c/v` が四本値と出来高）。

| フォルダ | 提供元 | 価格 | 銘柄・期間 | 用途 |
|---|---|---|---|---|
| `ohlcv-1h-dukascopy/` | Dukascopy | bid | XAUUSD：2015-01-01〜2026-10-30（70,062本） | RP-001 の標準データ |
| 同上 | Dukascopy | bid | EURUSD：2015-01-01〜2026-10-30（73,758本）。2026-11-10 追加。OANDA（2026-07〜11 の2,109本）と時刻が一致し、終値の差は中央値 0.2pips・95パーセンタイル 1.0pips | 第8.4版の候補の検証（`pipelines/aoi_v8/diagnose_v84.py EURUSD`・`level_test.py EURUSD`） |
| `ohlcv-1h-oanda/` | TradingView（OANDAフィード） | — | 14銘柄。指数4銘柄・金は 2025-01〜、FX8銘柄・BTCは 2026-01〜、いずれも 2026-10-28 まで | 第1回探索分析・箱の2要素モデル。RP-001 では照合用 |
| `ohlcv-5m-dukascopy/` | Dukascopy | bid | 5分足。XAUUSD：2015-01-01〜2026-10-30（838,710本）、EURUSD：同期間（884,887本）。gzip した列形式のJSON。2026-11-10 追加 | 執行足としての検証（`pipelines/aoi_v8/exec_5m.py`） |
| `ohlcv-1h/` | TradingView（フィード混在） | — | 14銘柄、2026-07-15〜10-23 | 初期の分析用 |
| `ohlcv-oanda-2026-11/` | TradingView（OANDAフィード） | — | 17銘柄。1h は 2026-07-01〜11-06、5分足は 2026-10-11〜11-06（取得できる最も古い日）。gzip した列形式のJSON | 実トレード記録の分析（`pipelines/journal/`） |
| `trades-2026-10.csv` | 手動記録 | — | 実トレード23件 | トレード分析 |
| `trades-journal-2026-11.csv` | Notion の記録と画像 | — | 実トレード41件（2026-10-04〜11-05）。エントリー・SL・TP・結果・本人のAOI評価と、画像と OANDA の足で特定したブレイク足の時刻（UTC） | `pipelines/journal/` |
| `ohlcv-1h-dukascopy/`、`ohlcv-5m-dukascopy/`、`ohlcv-1m-dukascopy/` | Dukascopy | bid | 日経（`JPNIDXJPY`＝JPN.IDX/JPY）：2026-01-01〜11-16。1h 5,152本、5分足 59,673本、1分足 295,942本。本人が取得した CSV を変換。2026-11-16 追加 | 手法 v1 の検出と、1分足の執行の確認。本人のチャート（Spreadex）とは価格が数十ポイントずれる |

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

1つの分析の中では、提供元を混ぜない。
