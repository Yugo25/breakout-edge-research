# RP-001 の実行スクリプト

研究計画 [RP-001](../plan.md)・[検証プロトコル](../protocol.md) を、データから順に実行する。計算の中身は [`src/breakout/`](../../../src/breakout/)、その仕様は [`docs/algorithms/`](../../../docs/algorithms/)。

## 実行

```bash
pip install -r requirements.txt
bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh   # 約3分（段階2には R 4.3 と lavaan 0.6-17 が必要）
python3 -m pytest                 # 検査と、検出結果の回帰テスト
```

| 順 | スクリプト | 内容 | 出力 |
|---|---|---|---|
| 1 | `detect_aoi.py` | AOIのブレイク事象を検出する。`--check 50` で先読みの検査 | `work/rp001/aoi_events.json` |
| 2 | `build_table.py` | 事象ごとの変数と成果（3つのスプレッド）。成果は探索期間だけ計算する | `work/rp001/events_table.csv` |
| 3 | `baseline.py` | 条件をそろえたランダムな足（1事象あたり5本）の成果 | `work/rp001/baseline_table.csv` |
| 4 | `stage1_summary.py` | 段階1の集計（記述統計とランダムとの比較） | `studies/01-rp001-aoi-breakbar-sem/results/stage1_summary.out` |
| 5 | `stage2_measurement.py` | 段階2：指標の分布と相関、AOIの2指標の信頼性、計算上の相関の確認 | `studies/01-rp001-aoi-breakbar-sem/results/stage2_reliability.out`、`work/rp001/stage2_data.csv` |
| 6 | `stage2_cfa.R` | 段階2：確認的因子分析（R・lavaan） | `studies/01-rp001-aoi-breakbar-sem/results/stage2_cfa.out` |
| 7 | `stage4_gate.py` | 段階4a・4b：指標ごとの確認と関門（学習用 2015〜2022年のみ） | `studies/01-rp001-aoi-breakbar-sem/results/stage4_gate.out` |
| 8 | `build_ext_table.py` | v0.7：伸びの成果と、v0.7 で加える変数（観測24本で区分を判定し直す） | `work/rp001/ext_table.csv` |
| 9 | `stage4_ext.py` | 段階4（v0.7）：伸びの予測と関門、感度分析 | `studies/01-rp001-aoi-breakbar-sem/results/stage4_ext.out` |
| 10 | `build_overview.py` | 現状の説明ページ（事象のチャート、通らなかったモデル、次の候補）。学習用の事象だけを使う | `studies/01-rp001-aoi-breakbar-sem/results/overview.html` |
| 11 | `trials.py` | 探索期間で試した設定の記録 | `studies/01-rp001-aoi-breakbar-sem/results/trials.csv` |

設定（パス・スプレッド・観測期間・乱数シード・成果を計算する区分）は `common.py` にまとめている。`work/` は作り直せるので git の管理外。

## 段階0：AOI判定の記録

判定ページの作り方は [`tools/expert-review/`](../../../tools/expert-review/)、手順は [検証の方法 §2](../../../docs/algorithms/validation-methods.md#2-専門家による判定とフィードバック)。各回の記録は [`studies/01-rp001-aoi-breakbar-sem/results/stage0_review/`](../results/stage0_review/)。

```bash
python3 tools/expert-review/make_round.py --round 6 --n 30   # 出題を作る（前の回の事象は除く）
python3 tools/expert-review/build_page.py --round 6          # 判定ページを作る
```

| 回 | 検出の版 | 件数 | 結果 | 判定ページ（非公開） |
|---|---|---|---|---|
| 1 | 第1版 | 30 | 呼べる 25件（83%）。反応の見落としを指摘 | (private page) |
| 2 | 第2版 | 4（中止） | 定義が本人の考え方と違うとの判定で中止。第2版を破棄 | (private page) |
| 3 | 第3版 | 30 | 呼べる 28件（93%）。実体での有効性判定（第4版）へ | (private page) |
| 4 | 第5版 | 3（中止） | 実体でのブレイクによるリセットを反映するため中止 | (private page) |
| 5 | 第6版 | 50（最終確認） | 呼べる 50件（100%）。段階0を通過し、第6版で固定 | (private page) |

第5回の出題を今のコードで作り直すと、`chain` だけが異なる（第5回の後に観測期間を10本から20本に変えたため。AOIそのものは同一）。
