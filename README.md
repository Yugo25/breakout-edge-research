# 1h-break-strategy

1h足のブレイクアウト手法に統計的な優位性があるかを、機械的なデータ収集と、結果を見る前に手順を固定した検定で検証するリポジトリ。

> **Overview (English)**
> A research repository that tests whether a discretionary 1-hour breakout strategy has a statistically verifiable edge. Every candidate breakout is detected mechanically (the detector was validated against the trader's own judgments), procedures and decision rules are committed before each analysis, and models are evaluated on held-out years. The first study, RP-001, is concluded: price traces of the AOI and the breakout candle carried little information about post-breakout moves. See the paper below.

## 第一段階の成果：RP-001 の論文

**[AOIとブレイク足の価格の痕跡は、ブレイク後の値動きを予測するか：XAUUSD 1時間足における、事前に手順を定めた検証](paper/rp001/paper.md)**（[PDF](paper/rp001/paper.pdf)）

- AOIの検出アルゴリズムを、本人の判定で妥当性を確かめて固定した（未見の50件すべて「AOIと呼べる」）。
- AOIのブレイク1,735件の成績は、条件をそろえたランダムな足と区別できなかった（TP 1R の期待値 −0.087R）。
- AOIとブレイク足の9指標、AOI × ブレイク足 の交互作用を使っても、学習に使っていない年の +1R到達・伸びの予測は改善しなかった。
- ブレイク足の大きさの見かけの効果は、SL の位置による計算上の関係だった。
- 確認期間（2023〜2024年）と保留期間は、次の研究のために未使用のまま残している。

図と事象のチャートでたどるまとめ：[`results/rp001/overview.html`](results/rp001/overview.html)（ダウンロードしてブラウザで開く）

## 手法

1. 1h足が AOI（注文が溜まっていて、価格が何度も反応した価格帯）を**実体でブレイクして確定**するのを確認する。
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
| 2026-11-06 | RP-001 段階2：AOIの2指標（反応回数・密集度）は負の相関（r = −0.578）で、同じ「強さ」を測っていない。第3指標の候補4つも、ブレイク足の3指標も、1つの因子にまとまらない。AOIもブレイク足も潜在変数にせず、研究計画を改訂する | [RP-001 段階2](reports/2026-11-06-rp001-stage2.md) |
| 2026-11-06 | RP-001 段階4：AOIの6指標とブレイク足の3指標を加えても、学習に使っていない年の +1R到達の予測は良くならなかった（関門を通過せず）。ブレイク足の実体が大きいほど到達率は低く、SLの位置による計算上の依存と合う | [RP-001 段階4の関門](reports/2026-11-06-rp001-stage4-gate.md) |
| 2026-11-06 | RP-001 段階4（v0.7）：成果を「伸び」（ブレイク足否定まで最大24本、ATR(形成時間)単位）に変えても、AOI × ブレイク足 のモデルは予測を改善しなかった（関門を通過せず）。伸びを説明したのは否定までの距離（＝ブレイク足の大きさ）で、否定の線を固定すると何も予測できない | [RP-001 段階4（v0.7）](reports/2026-11-06-rp001-stage4-v07-extension.md) |
| 2026-11-06 | RP-002（探索）：ブレイク足の形（ヒゲと実体のバランス）は、固定の ±1×ATR の線で測るとブレイク後の値動きを予測しなかった（学習に使っていない年で差 +2.1ポイント）。コマ足が勝てないように見えるのは、主に SL の近さによる | [RP-002 ブレイク足の形](reports/2026-11-06-rp002-breakbar-shape.md) |
| 2026-11-06 | RP-003（探索）：ブレイクの確定に深い抜け（0.3〜1.0×ATR、ヒゲの外側）を求めても、成績は変わらなかった。浅い抜けの失敗は避けられるが、うまくいく事象でも入る位置が悪くなり、打ち消し合う | [RP-003 ブレイクの確定基準](reports/2026-11-06-rp003-break-confirmation.md) |
| 2026-11-12 | RP-005（探索）：ブレイク後の値動きを6つの時間帯の「軌道」として潜在成長モデルで表した。方向の動き（ドリフト）は事象ごとの違いとして取り出せず、学習に使っていない年でも予測できなかった（順位相関 +0.015、95%区間 −0.097〜+0.128）。値動きの大きさ（拡大）は予測できた（+0.26）が、説明したのは時間帯・ボラティリティの水準とブレイク足の大きさで、AOI の上乗せはなかった | [RP-005 軌道の LGM](reports/2026-11-12-rp005-trajectory-lgm.md) |

いずれも探索期間での結果。確認期間・保留期間のデータは、まだ使っていない。

## 研究計画

| ID | タイトル | 状態 |
|---|---|---|
| [RP-005](docs/research-plans/005-post-break-trajectory-lgm.md) | ブレイク後の値動きの軌道を潜在成長モデルで表し、AOI・ブレイク足・文脈で説明できるか | 探索の結果あり v0.3（[レポート](reports/2026-11-12-rp005-trajectory-lgm.md)） |
| [RP-003](docs/research-plans/003-break-confirmation.md) | ブレイクの確定基準（抜け幅）を変えると、ブレイク後の値動きは変わるか | 探索の結果あり v0.1（[レポート](reports/2026-11-06-rp003-break-confirmation.md)） |
| [RP-002](docs/research-plans/002-breakbar-shape.md) | ブレイク足の形（ヒゲと実体のバランス）は、ブレイク後の値動きを予測するか | 探索の結果あり v0.1（[レポート](reports/2026-11-06-rp002-breakbar-shape.md)） |
| [RP-001](docs/research-plans/001-aoi-breakbar-sem.md) | AOIとブレイク足の特徴による、価格目標到達の予測 | 完了（結論、2026-11-06）v0.7（[検証プロトコル](docs/research-plans/001-protocol.md)・[論文](paper/rp001/paper.md)） |

計画の書き方と運用のルールは [`docs/research-plans/README.md`](docs/research-plans/README.md)。

## リポジトリの構成

```
paper/rp001/        RP-001 の論文（Markdown・PDF・図とその作成スクリプト）
docs/
  research-plans/   研究計画と検証プロトコル
  algorithms/       アルゴリズムと検証方法の仕様書
  decision-log.md   決めたことと、その理由
src/breakout/       共通のライブラリ（AOI検出・成果・特徴量・ベースライン・期間）
pipelines/rp001/    RP-001 の実行スクリプト（run_all.sh）
tools/expert-review/ 専門家による判定ページの作成
results/rp001/      公開する結果（判定の記録・集計・回帰テストの指紋）
reports/            日付付きの結果レポート
tests/              検査（pytest）
data/               価格データ
stats/ aoi/ labeling/  RP-001 より前の分析（履歴として残す）
```

### 仕様と設計（`docs/`）

| パス | 内容 |
|---|---|
| [`docs/research-plans/`](docs/research-plans/) | 番号付きの研究計画と、検証プロトコル（基準・方法・手順） |
| [`docs/algorithms/aoi-detection.md`](docs/algorithms/aoi-detection.md) | AOI検出アルゴリズム（第7版。RP-001〜003 は第6版）：規則、パラメータ、判定のフィードバックによる版の経緯、限界 |
| [`docs/algorithms/outcome-rules.md`](docs/algorithms/outcome-rules.md) | 売買の成果（エントリー・SL・+1R/+2R到達・Net R）の計算規則 |
| [`docs/algorithms/features.md`](docs/algorithms/features.md) | ブレイク足の指標と共変量 |
| [`docs/algorithms/validation-methods.md`](docs/algorithms/validation-methods.md) | 検証の方法（先読みの検査、専門家による判定、ランダムとの比較、ブートストラップ、期間の分割、回帰テスト） |
| [`docs/decision-log.md`](docs/decision-log.md) | 研究の進め方で決めたことと、その理由・決定者 |
| [`docs/strategy-rules.md`](docs/strategy-rules.md) | 売買ルール（エントリー・SL・TP）と、検証で再現するときの式 |
| [`docs/stats-approach.md`](docs/stats-approach.md) | 優位性と各条件を統計的に証明するための設計（検定・混合モデル・SEM） |
| [`docs/prereg.md`](docs/prereg.md) | 事前登録のテンプレート |

RP-001 より前の設計（[`box-model.md`](docs/box-model.md)・[`aoi-definition.md`](docs/aoi-definition.md)・[`aoi-model.md`](docs/aoi-model.md)・[`manual-collection-protocol.md`](docs/manual-collection-protocol.md)）も、経緯として残している。

### コードと結果

| パス | 内容 |
|---|---|
| [`src/breakout/`](src/breakout/) | 共通のライブラリ。各モジュールは `docs/algorithms/` の仕様に対応する |
| [`pipelines/rp001/`](pipelines/rp001/) | RP-001 をデータから順に実行するスクリプトと、AOI判定の各回の記録 |
| [`tools/expert-review/`](tools/expert-review/) | 機械の検出を本人が判定するページの作成 |
| [`results/rp001/`](results/rp001/) | AOI判定の出題・回答（`stage0_review/`）、各段階の集計、試行の記録、回帰テストの指紋、現状の説明ページ（`overview.html`） |
| [`tests/`](tests/) | 成果の計算（13ケース）、AOI検出の規則（合成チャート8ケース）、検出結果の回帰テスト |

### 結果（`reports/`）

| パス | 内容 |
|---|---|
| [`reports/2026-11-06-rp003-break-confirmation.md`](reports/2026-11-06-rp003-break-confirmation.md) | RP-003（探索）：ブレイクの確定基準（抜け幅）を変えた比較（チャートは `results/rp003/break_page.html`） |
| [`reports/2026-11-06-rp002-breakbar-shape.md`](reports/2026-11-06-rp002-breakbar-shape.md) | RP-002（探索）：ブレイク足の形とブレイク後の値動き（チャートは `results/rp002/shape_page.html`） |
| [`reports/2026-11-06-rp001-stage4-v07-extension.md`](reports/2026-11-06-rp001-stage4-v07-extension.md) | RP-001 段階4（v0.7）：ブレイク後の「伸び」の予測と関門 |
| [`reports/2026-11-06-rp001-stage4-gate.md`](reports/2026-11-06-rp001-stage4-gate.md) | RP-001 段階4a・4b：指標ごとの確認と、予測の情報があるかの関門 |
| [`reports/2026-11-06-rp001-stage2.md`](reports/2026-11-06-rp001-stage2.md) | RP-001 段階2：測定モデル（信頼性・確認的因子分析） |
| [`reports/2026-11-05-rp001-stage1.md`](reports/2026-11-05-rp001-stage1.md) | RP-001 段階1：記述統計とランダムとの比較 |
| [`reports/2026-10-28-box-two-factor.md`](reports/2026-10-28-box-two-factor.md) | 箱の2要素モデルの探索結果 |
| [`reports/2026-10-28-explore-run1.md`](reports/2026-10-28-explore-run1.md) | 第1回探索分析（5要素モデル） |
| [`reports/2026-10-analysis.md`](reports/2026-10-analysis.md) | 2026/10/04〜10/21 の実トレード23件の分析（成績・暗黙知の言語化・アルゴリズム仕様案） |
| [`reports/2026-10-chart-observations.md`](reports/2026-10-chart-observations.md) | 各トレードのチャート画像60枚の読み取りメモ |
| [`reports/2026-10-notion-notes.md`](reports/2026-10-notion-notes.md) | トレード記録（Notion）本文の要約 |

### データ（`data/`）

提供元・取得方法・照合の結果は [`data/README.md`](data/README.md)。

| パス | 内容 |
|---|---|
| `data/ohlcv-1h-dukascopy/` | Dukascopy の XAUUSD 1h足（2015-01〜2026-10）。**RP-001 の標準データ** |
| `data/ohlcv-1h-oanda/` | OANDAフィードの1h足（14銘柄）。指数4銘柄・金は 2025-01〜、FX8銘柄・BTCは 2026-01〜、いずれも 2026-10-28 まで。第1回探索分析・箱の2要素モデルで使用 |
| `data/ohlcv-1h/` | TradingView の1h足（2026/7/15〜10/23、14銘柄・フィード混在）。初期の分析用 |
| `data/trades-2026-10.csv` | 実トレード23件の特徴量 |

### RP-001 より前の分析

| パス | 内容 |
|---|---|
| [`stats/`](stats/) | 第1回探索分析・箱の2要素モデルの事象テーブル作成、先読みの検査、R による分析。[`stats/sem/models.lavaan.R`](stats/sem/models.lavaan.R) は SEM の lavaan 雛形 |
| [`aoi/`](aoi/) | AOIの自動検出と、裁量のAOIとの照合テスト（[`aoi/README.md`](aoi/README.md)） |
| [`labeling/`](labeling/) | AOIのブラインド判定ページの出題データと集計（[`labeling/README.md`](labeling/README.md)） |

## 再現方法

```bash
pip install -r requirements.txt

# RP-001（段階2まで。約3分。段階2には R と lavaan が必要）
bash pipelines/rp001/run_all.sh
bash pipelines/rp005/run_all.sh     # RP-005（約11分）
python3 -m pytest                    # 検査と回帰テスト（速い検査だけなら -m "not slow"）

# RP-001 より前の分析（R の lme4・lavaan も必要）
python3 stats/build_events.py && python3 stats/check_lookahead.py && Rscript stats/explore_analysis.R
python3 stats/build_box_events.py --baseline && python3 stats/check_box_lookahead.py && Rscript stats/box_analysis.R && python3 stats/box_baseline_matched.py
```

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
- [x] RP-001 段階0：AOIの検出と、判定・フィードバックによる妥当性の確認（5回・計117件の判定。最終確認50件で100%）
- [x] RP-001 段階1：記述統計とランダムとの比較 → `reports/2026-11-05-rp001-stage1.md`
- [x] RP-001：アルゴリズムと検証方法を仕様書・ライブラリ・検査に整理 → `docs/algorithms/`、`src/breakout/`、`tests/`
- [x] RP-001 段階2：測定モデル → `reports/2026-11-06-rp001-stage2.md`（AOI・ブレイク足とも潜在変数にならない）
- [x] RP-001：段階2の結果を受けて研究計画を v0.6 に改訂（観測変数のモデル）
- [x] RP-001 段階4a・4b：指標ごとの確認と関門 → `reports/2026-11-06-rp001-stage4-gate.md`（関門を通過せず）
- [x] RP-001 v0.7：成果を「伸び」に変えて関門を当て直す → `reports/2026-11-06-rp001-stage4-v07-extension.md`（関門を通過せず）
- [x] RP-001：結論として区切り、論文にまとめる → `paper/rp001/paper.md`
- [x] RP-002（探索）：ブレイク足の形 → `reports/2026-11-06-rp002-breakbar-shape.md`（形の情報は見つからず）
- [x] RP-003（探索）：ブレイクの確定基準 → `reports/2026-11-06-rp003-break-confirmation.md`（どの基準でも成績は変わらず）
- [ ] 次の研究：浅い抜けの失敗をブレイク時点で見分けられるか／押し目エントリー／ヒゲなしブレイクの仮説／SL の置き方を損益で比べる
- [ ] 判定ページ第2版の回答と、リアルタイム記録
- [ ] 5m足で実際のエントリー（ヒゲができ終わった時点）を再現する
- [ ] 確認期間・銘柄の外での確認（箱の2要素モデルは、確認期間での検出力が約30%）
- [ ] 保留期間での再検定 → 実運用での逐次検定
