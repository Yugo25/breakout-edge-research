# 1h-break-strategy

1h足のブレイクアウト手法に統計的な優位性があるかを、機械的なデータ収集と事前登録にもとづく検定で検証するリポジトリ。

> **Overview (English)**
> A research repository that tests whether a discretionary 1-hour breakout strategy has a statistically verifiable edge. Instead of relying on hand-picked trades, it detects every candidate breakout mechanically from OANDA price data, defines hypotheses before looking at confirmation data (pre-registration), and evaluates them with mixed-effects models, structural equation modeling (lavaan), and out-of-sample validation.

## 手法

1. 1h足が AOI（注文が溜まっている価格帯・箱）を**実体でブレイクして確定**するのを確認する。
2. 次の1h足が形成されている間にエントリーする。
3. SLはブレイク足の安値（ショートは高値）の少し外。ブレイク足が否定されたら、ブレイクも否定されたとみなす。
4. TPは進行方向の次の1h AOIを基準に、RR 1:1〜1:2 の範囲で決める。

詳しくは [`docs/strategy-rules.md`](docs/strategy-rules.md)。

## これまでの主な結果

| 日付 | 結果 | レポート |
|---|---|---|
| 2026-10-28 | 水平線として定義したAOIの質（5要素）は、ブレイクの成否を予測しなかった（交差検証AUC 0.495）。フィルタなしの期待値はマイナス | [第1回探索分析](reports/2026-10-28-explore-run1.md) |
| 2026-10-28 | 箱として定義し直すと、反応回数に仮説どおりの小さな効果が出た（片側 p = .033）。形成時間は有意でなく、箱のブレイク全体はランダムな足と同等 | [箱の2要素モデル](reports/2026-10-28-box-two-factor.md) |
| 2026-11-05 | RP-001：ゴールドのAOI（反応が集まっている価格帯）のブレイク1,735件。全体の期待値はマイナス（TP 1Rで −0.087R）で、条件をそろえたランダムな足との差は統計的に区別できない（+1R到達率 +2.1ポイント、95%信頼区間 −0.8〜+4.8） | [RP-001 段階1](reports/2026-11-05-rp001-stage1.md) |

いずれも探索期間での結果。確認期間のデータは、まだ使っていない。

## 研究計画

| ID | タイトル | 状態 |
|---|---|---|
| [RP-001](docs/research-plans/001-aoi-breakbar-sem.md) | AOIの構造的強さとブレイク足の強さによる、価格目標到達の予測（SEM） | 計画 v0.5（[検証プロトコル](docs/research-plans/001-protocol.md)） |

計画の書き方と運用のルールは [`docs/research-plans/README.md`](docs/research-plans/README.md)。

## リポジトリの構成

### 設計・定義（`docs/`）

| パス | 内容 |
|---|---|
| [`docs/research-plans/`](docs/research-plans/) | 番号付きの研究計画 |
| [`docs/strategy-rules.md`](docs/strategy-rules.md) | 売買ルール（エントリー・SL・TP）と、検証で再現するときの式 |
| [`docs/stats-approach.md`](docs/stats-approach.md) | 優位性と各条件を統計的に証明するための設計（検定・混合モデル・SEM） |
| [`docs/prereg.md`](docs/prereg.md) | 事前登録のテンプレート。期間の分割（探索・確認・保留）もここで固定 |
| [`docs/box-model.md`](docs/box-model.md) | 箱（レンジ）の2要素モデル（反応回数・形成時間）。結果を見る前にコミットした定義 |
| [`docs/aoi-definition.md`](docs/aoi-definition.md) | 水平線としてのAOIの客観的な定義と、「質が良い」ことの検証方法 |
| [`docs/aoi-model.md`](docs/aoi-model.md) | AOIの質の5要素モデル（認知度・防衛の実績・鮮度・燃料の蓄積・防衛の消耗）と誤差の構造 |
| [`docs/manual-collection-protocol.md`](docs/manual-collection-protocol.md) | 裁量のAOI判断を学習・検証するためのデータ収集の手順 |

### 結果（`reports/`）

| パス | 内容 |
|---|---|
| [`reports/2026-11-05-rp001-stage1.md`](reports/2026-11-05-rp001-stage1.md) | RP-001 段階1：記述統計とランダムとの比較 |
| [`reports/2026-10-28-box-two-factor.md`](reports/2026-10-28-box-two-factor.md) | 箱の2要素モデルの探索結果 |
| [`reports/2026-10-28-explore-run1.md`](reports/2026-10-28-explore-run1.md) | 第1回探索分析（5要素モデル） |
| [`reports/2026-10-analysis.md`](reports/2026-10-analysis.md) | 2026/10/04〜10/21 の実トレード23件の分析（成績・暗黙知の言語化・アルゴリズム仕様案） |
| [`reports/2026-10-chart-observations.md`](reports/2026-10-chart-observations.md) | 各トレードのチャート画像60枚の読み取りメモ |
| [`reports/2026-10-notion-notes.md`](reports/2026-10-notion-notes.md) | トレード記録（Notion）本文の要約 |

### コード

| パス | 内容 |
|---|---|
| [`stats/`](stats/) | 事象テーブルの作成（`build_events.py`・`build_box_events.py`）、先読みの検査（`check_*lookahead.py`）、R による分析（`explore_analysis.R`・`box_analysis.R`） |
| [`stats/sem/models.lavaan.R`](stats/sem/models.lavaan.R) | SEM（MIMIC・多母集団・媒介・二水準）の lavaan 雛形 |
| [`aoi/`](aoi/) | AOIの自動検出と、裁量のAOIとの照合テスト（[`aoi/README.md`](aoi/README.md)） |
| [`labeling/`](labeling/) | AOIのブラインド判定ページの出題データと集計（[`labeling/README.md`](labeling/README.md)）。`labeling/v2/` は第2版（110問。判定ページ：(private page) 、非公開） |

### データ（`data/`）

提供元・取得方法・照合の結果は [`data/README.md`](data/README.md)。

| パス | 内容 |
|---|---|
| `data/ohlcv-1h-dukascopy/` | Dukascopy の XAUUSD 1h足（2015-01〜2026-10）。**RP-001 の標準データ** |
| `data/ohlcv-1h-oanda/` | OANDAフィードの1h足（14銘柄）。指数4銘柄・金は 2025-01〜、FX8銘柄・BTCは 2026-01〜、いずれも 2026-10-28 まで。第1回探索分析・箱の2要素モデルで使用 |
| `data/ohlcv-1h/` | TradingView の1h足（2026/7/15〜10/23、14銘柄・フィード混在）。初期の分析用 |
| `data/trades-2026-10.csv` | 実トレード23件の特徴量 |

## 再現方法

Python 3 と R（`lme4`・`lavaan`）が必要。

```bash
# 第1回探索分析（5要素モデル）
python3 stats/build_events.py
python3 stats/check_lookahead.py
Rscript stats/explore_analysis.R

# 箱の2要素モデル
python3 stats/build_box_events.py --baseline
python3 stats/check_box_lookahead.py
Rscript stats/box_analysis.R
python3 stats/box_baseline_matched.py
```

出力は `stats/*.out` に保存している。

## 進捗

- [x] 実トレードの分析 → `reports/`
- [x] AOI検出の再現率テスト（裁量の線を機械が拾えるか）→ `aoi/`
- [x] ブラインド判定（機械の線を裁量でもAOIと呼ぶか）→ `labeling/`（スコアと等級の相関 0.09）
- [x] 統計的検証の設計 → `docs/stats-approach.md`
- [x] データをOANDAにそろえ、事象テーブルを作成（7,142件）→ 第1回探索分析
- [x] 箱の2要素モデルを探索期間で検定
- [x] 研究計画 RP-001 を作成
- [x] RP-001：ゴールドの長期データ（Dukascopy 2015〜）を取得・照合
- [x] RP-001：検証プロトコル（基準・方法・手順）を確定
- [x] RP-001 段階0：AOIの検出と、判定・フィードバックによる妥当性の確認（5回・計163件の判定。最終確認50件で100%）
- [x] RP-001 段階1：記述統計とランダムとの比較 → `reports/2026-11-05-rp001-stage1.md`
- [ ] RP-001 段階2〜5：測定モデル → 検出力 → 予測モデル → 事前登録
- [ ] 判定ページ第2版の回答と、リアルタイム記録
- [ ] 5m足で実際のエントリー（ヒゲができ終わった時点）を再現する
- [ ] 確認期間・銘柄の外での確認（箱の2要素モデルは、確認期間での検出力が約30%）
- [ ] 保留期間での再検定 → 実運用での逐次検定
