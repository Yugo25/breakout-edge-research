# データ

価格データはすべて1h足・UTC。各JSONは列形式（`bars.t` がUNIX秒、`bars.o/h/l/c/v` が四本値と出来高）。

| フォルダ | 提供元 | 価格 | 銘柄・期間 | 用途 |
|---|---|---|---|---|
| `ohlcv-1h-dukascopy/` | Dukascopy | bid | XAUUSD：2015-01-01〜2026-10-30（70,062本） | RP-001 の標準データ |
| `ohlcv-1h-oanda/` | TradingView（OANDAフィード） | — | 14銘柄。指数4銘柄・金は 2025-01〜、FX8銘柄・BTCは 2026-01〜、いずれも 2026-10-28 まで | 第1回探索分析・箱の2要素モデル。RP-001 では照合用 |
| `ohlcv-1h/` | TradingView（フィード混在） | — | 14銘柄、2026-07-15〜10-23 | 初期の分析用 |
| `trades-2026-10.csv` | 手動記録 | — | 実トレード23件 | トレード分析 |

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

1つの分析の中では、提供元を混ぜない。
