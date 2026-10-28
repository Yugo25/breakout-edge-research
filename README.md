# 1h-break-strategy

1hブレイク手法（1h足でAOIの実体ブレイク確定を確認 → 次の1h足の形成中にエントリー、SLはブレイク足の高安値、TPは次の1h AOI基準でRR 1〜2）を検証し、言語化・アルゴリズム化するためのリポジトリ。

## 構成

| パス | 内容 |
|---|---|
| `reports/2026-10-analysis.md` | 2026/10/04〜10/21の全23トレードの分析（成績・暗黙知の言語化・アルゴリズム仕様案・課題） |
| `reports/2026-10-chart-observations.md` | Notionの各トレードページのチャート画像60枚の読み取りメモ |
| `reports/2026-10-notion-notes.md` | Notionの本文の要約メモ |
| `data/trades-2026-10.csv` | 23トレードの特徴量（トレンド方向・AOI位置・入り方・RR・結果など） |
| `data/ohlcv-1h/` | TradingViewの1h足（2026/7/15〜10/23、14銘柄） |
| `aoi/` | AOI自動検出と、あなたのAOIとの照合テスト（詳細は `aoi/README.md`） |
| `labeling/` | AOIブラインド判定ページの出題データと集計 |
| `docs/strategy-rules.md` | 売買ルール（エントリー・SL・TP）と、検証で再現するときの式・未確定事項 |
| `docs/aoi-definition.md` | AOIの客観的な定義（特徴量・採用条件）と、「質が良い」ことの検証方法（結果で定義し、予測モデルを確認期間で検定） |
| `docs/stats-approach.md` | 優位性と各条件を統計的に証明するための設計（検定・混合モデル・SEM、モデル図つき） |
| `docs/prereg.md` | 事前登録のテンプレート（確認期間のデータを見る前に記入してコミットする） |
| `stats/sem/models.lavaan.R` | 補助的なSEM（MIMIC・多母集団・媒介・二水準）の lavaan 雛形（未実行） |

## 進め方

1. ✅ トレード記録の分析 → `reports/`
2. ✅ AOI検出の再現率テスト（あなたの線を機械が拾えるか）→ `aoi/`
3. ✅ ブラインド判定（機械の線をあなたもAOIと呼ぶか）→ `labeling/`（スコアと等級の相関0.09。結果は `labeling/README.md`）
4. ✅ 統計的検証の設計 → `docs/stats-approach.md`
5. ⏳ データをOANDAにそろえて期間を伸ばす（指数3銘柄は現在 FX・IG・Capital.com）→ 事前登録 → 事象テーブル作成 → 優位性と条件の検定（並べ替え検定・混合効果モデル・事象内対比較）
6. ⏳ AOIの質の予測モデルを作り、AOI得点を作り直す（定義は `docs/aoi-definition.md`。人の判定はモデルに入れず、同じ基準で比較する。SEMは補助）
7. ⏳ 確認期間・保留期間での再検定 → 実運用での逐次検定
