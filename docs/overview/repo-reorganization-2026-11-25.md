# リポジトリの整理（2026-11-25）

本人の依頼（「今までたくさんのアルゴリズムを作ってきたから、それらを一旦整理して、repository をわかりやすい見やすいものとしてまとめて欲しい」）で、研究ごとに散らばっていたファイルを `studies/<番号>-<名前>/` にまとめ直した（決定 X2-22）。中身は変えていない（ファイルの場所と、ファイルの中のパスの書き方だけ）。

## 確かめたこと

- `python3 -m pytest`（回帰テストを含む129件）が通る。すべての `.py` がコンパイルできる。
- Markdown の相対リンク（218ファイル）がすべて存在するファイルを指す。
- 代表的なパイプラインを新しい場所から実行し、出力が整理前と同じになった：RP-007（`run_all.sh`）、RP-006（`run_all.sh`。`trials.csv` は実行日の列だけが変わったので元に戻した）、RP-001 の検出〜段階1、実トレード記録（`run_all.sh`。RP-004 の検出を呼ぶ相対パスも確かめた）、AOI 第8版の段階0の照合（`check_stage0.py`）、R6 の照合（43件すべて一致）、手法 09 の期間ごとの集計。
- 研究の出力（`results/` の中の `.out`・`.csv`・`.json`・`.html`）は、実行した時点の記録なので、中に書かれた古いパスは書き換えていない。

## 旧 → 新

| 旧 | 新 |
|---|---|
| `aoi` | `studies/00-early-exploration/aoi` |
| `labeling` | `studies/00-early-exploration/labeling` |
| `stats` | `studies/00-early-exploration/stats` |
| `docs/aoi-definition.md` | `studies/00-early-exploration/design/aoi-definition.md` |
| `docs/aoi-model.md` | `studies/00-early-exploration/design/aoi-model.md` |
| `docs/box-model.md` | `studies/00-early-exploration/design/box-model.md` |
| `docs/manual-collection-protocol.md` | `studies/00-early-exploration/design/manual-collection-protocol.md` |
| `docs/stats-approach.md` | `studies/00-early-exploration/design/stats-approach.md` |
| `docs/strategy-rules.md` | `studies/00-early-exploration/design/strategy-rules.md` |
| `docs/prereg.md` | `docs/prereg-template.md` |
| `docs/research-plans/README.md` | `docs/research-process.md` |
| `docs/method/1h-eq-break-method.md` | `docs/algorithms/eq-break-method-v1.md` |
| `docs/method/exec-1m-v2.md` | `docs/algorithms/exec-1m-v2.md` |
| `docs/method/exec-4h-5m.md` | `docs/algorithms/exec-4h-5m.md` |
| `reports/2026-11-08-progress-summary.md` | `docs/overview/progress-2026-11-08.md` |
| `docs/research-plans/001-aoi-breakbar-sem.md` | `studies/01-rp001-aoi-breakbar-sem/plan.md` |
| `docs/research-plans/001-protocol.md` | `studies/01-rp001-aoi-breakbar-sem/protocol.md` |
| `docs/research-plans/002-breakbar-shape.md` | `studies/02-rp002-breakbar-shape/plan.md` |
| `docs/research-plans/003-break-confirmation.md` | `studies/03-rp003-break-confirmation/plan.md` |
| `docs/research-plans/004-break-quality.md` | `studies/04-rp004-break-quality/plan.md` |
| `docs/research-plans/005-post-break-trajectory-lgm.md` | `studies/07-rp005-post-break-trajectory/plan.md` |
| `docs/research-plans/006-entry-timing.md` | `studies/08-rp006-entry-timing/plan.md` |
| `docs/research-plans/007-eq-break-follow-through.md` | `studies/10-rp007-eq-break-follow-through/plan.md` |
| `pipelines/rp001` | `studies/01-rp001-aoi-breakbar-sem/pipeline` |
| `results/rp001` | `studies/01-rp001-aoi-breakbar-sem/results` |
| `paper/rp001` | `studies/01-rp001-aoi-breakbar-sem/paper` |
| `pipelines/rp002` | `studies/02-rp002-breakbar-shape/pipeline` |
| `results/rp002` | `studies/02-rp002-breakbar-shape/results` |
| `pipelines/rp003` | `studies/03-rp003-break-confirmation/pipeline` |
| `results/rp003` | `studies/03-rp003-break-confirmation/results` |
| `pipelines/rp004` | `studies/04-rp004-break-quality/pipeline` |
| `results/rp004` | `studies/04-rp004-break-quality/results` |
| `pipelines/journal` | `studies/05-trade-journal/pipeline` |
| `results/journal` | `studies/05-trade-journal/results` |
| `pipelines/aoi_v8` | `studies/06-aoi-v8-detection/pipeline` |
| `results/aoi-v8` | `studies/06-aoi-v8-detection/results` |
| `results/aoi-feedback` | `studies/06-aoi-v8-detection/feedback` |
| `pipelines/rp005` | `studies/07-rp005-post-break-trajectory/pipeline` |
| `results/rp005` | `studies/07-rp005-post-break-trajectory/results` |
| `pipelines/rp006` | `studies/08-rp006-entry-timing/pipeline` |
| `results/rp006` | `studies/08-rp006-entry-timing/results` |
| `pipelines/method_v1` | `studies/09-eq-break-method/pipeline` |
| `results/method-v1` | `studies/09-eq-break-method/results` |
| `pipelines/rp007` | `studies/10-rp007-eq-break-follow-through/pipeline` |
| `results/rp007` | `studies/10-rp007-eq-break-follow-through/results` |
| `reports/2026-10-28-box-two-factor.md` | `studies/00-early-exploration/reports/2026-10-28-box-two-factor.md` |
| `reports/2026-10-28-explore-run1.md` | `studies/00-early-exploration/reports/2026-10-28-explore-run1.md` |
| `reports/2026-10-analysis.md` | `studies/00-early-exploration/reports/2026-10-analysis.md` |
| `reports/2026-10-chart-observations.md` | `studies/00-early-exploration/reports/2026-10-chart-observations.md` |
| `reports/2026-10-notion-notes.md` | `studies/00-early-exploration/reports/2026-10-notion-notes.md` |
| `reports/2026-11-05-rp001-stage1.md` | `studies/01-rp001-aoi-breakbar-sem/reports/2026-11-05-rp001-stage1.md` |
| `reports/2026-11-06-rp001-stage2.md` | `studies/01-rp001-aoi-breakbar-sem/reports/2026-11-06-rp001-stage2.md` |
| `reports/2026-11-06-rp001-stage4-gate.md` | `studies/01-rp001-aoi-breakbar-sem/reports/2026-11-06-rp001-stage4-gate.md` |
| `reports/2026-11-06-rp001-stage4-v07-extension.md` | `studies/01-rp001-aoi-breakbar-sem/reports/2026-11-06-rp001-stage4-v07-extension.md` |
| `reports/2026-11-06-rp002-breakbar-shape.md` | `studies/02-rp002-breakbar-shape/reports/2026-11-06-rp002-breakbar-shape.md` |
| `reports/2026-11-06-rp003-break-confirmation.md` | `studies/03-rp003-break-confirmation/reports/2026-11-06-rp003-break-confirmation.md` |
| `reports/2026-11-08-rp004-break-quality.md` | `studies/04-rp004-break-quality/reports/2026-11-08-rp004-break-quality.md` |
| `reports/2026-11-08-journal-analysis.md` | `studies/05-trade-journal/reports/2026-11-08-journal-analysis.md` |
| `reports/2026-11-09-aoi-v8-prototype.md` | `studies/06-aoi-v8-detection/reports/2026-11-09-aoi-v8-prototype.md` |
| `reports/2026-11-09-aoi-v82-rr-backtest.md` | `studies/06-aoi-v8-detection/reports/2026-11-09-aoi-v82-rr-backtest.md` |
| `reports/2026-11-10-aoi-v84-diagnosis.md` | `studies/06-aoi-v8-detection/reports/2026-11-10-aoi-v84-diagnosis.md` |
| `reports/2026-11-10-aoi-v84-eurusd-and-line-test.md` | `studies/06-aoi-v8-detection/reports/2026-11-10-aoi-v84-eurusd-and-line-test.md` |
| `reports/2026-11-10-aoi-v84-exec-5m.md` | `studies/06-aoi-v8-detection/reports/2026-11-10-aoi-v84-exec-5m.md` |
| `reports/2026-11-10-aoi-v85-candidate.md` | `studies/06-aoi-v8-detection/reports/2026-11-10-aoi-v85-candidate.md` |
| `reports/2026-11-11-aoi-v86-candidate.md` | `studies/06-aoi-v8-detection/reports/2026-11-11-aoi-v86-candidate.md` |
| `reports/2026-11-11-continuation-after-1h-break.md` | `studies/06-aoi-v8-detection/reports/2026-11-11-continuation-after-1h-break.md` |
| `reports/2026-11-12-rp005-trajectory-lgm.md` | `studies/07-rp005-post-break-trajectory/reports/2026-11-12-rp005-trajectory-lgm.md` |
| `reports/2026-11-13-rp006-entry-timing.md` | `studies/08-rp006-entry-timing/reports/2026-11-13-rp006-entry-timing.md` |
| `reports/2026-11-14-manual-entry-simulation-review.md` | `studies/09-eq-break-method/reports/2026-11-14-manual-entry-simulation-review.md` |
| `reports/2026-11-15-exec-1m-design.md` | `studies/09-eq-break-method/reports/2026-11-15-exec-1m-design.md` |
| `reports/2026-11-16-method-v1-2-revision.md` | `studies/09-eq-break-method/reports/2026-11-16-method-v1-2-revision.md` |
| `reports/2026-11-16-method-v1.md` | `studies/09-eq-break-method/reports/2026-11-16-method-v1.md` |
| `reports/2026-11-17-method-v1-3-revision.md` | `studies/09-eq-break-method/reports/2026-11-17-method-v1-3-revision.md` |
| `reports/2026-11-17-method-v1-4-revision.md` | `studies/09-eq-break-method/reports/2026-11-17-method-v1-4-revision.md` |
| `reports/2026-11-17-method-v1-6-revision.md` | `studies/09-eq-break-method/reports/2026-11-17-method-v1-6-revision.md` |
| `reports/2026-11-17-method-v1-7-2015-2022.md` | `studies/09-eq-break-method/reports/2026-11-17-method-v1-7-2015-2022.md` |
| `reports/2026-11-17-method-v1-7-revision.md` | `studies/09-eq-break-method/reports/2026-11-17-method-v1-7-revision.md` |
| `reports/2026-11-22-exec-1m-v2.md` | `studies/09-eq-break-method/reports/2026-11-22-exec-1m-v2.md` |
| `reports/2026-11-17-rp007-follow-through.md` | `studies/10-rp007-eq-break-follow-through/reports/2026-11-17-rp007-follow-through.md` |
| `tools/tradingview/aoi_break_v7.pine` | `tools/tradingview/archive/aoi_break_v7.pine` |
| `tools/tradingview/aoi_break_v81.pine` | `tools/tradingview/archive/aoi_break_v81.pine` |
| `tools/tradingview/aoi_break_v82.pine` | `tools/tradingview/archive/aoi_break_v82.pine` |
| `tools/tradingview/aoi_break_v83.pine` | `tools/tradingview/archive/aoi_break_v83.pine` |
| `tools/tradingview/aoi_break_v84.pine` | `tools/tradingview/archive/aoi_break_v84.pine` |
| `tools/tradingview/aoi_break_v85.pine` | `tools/tradingview/archive/aoi_break_v85.pine` |
| `tools/tradingview/aoi_break_v85_mtf.pine` | `tools/tradingview/archive/aoi_break_v85_mtf.pine` |
| `tools/tradingview/aoi_break_v86.pine` | `tools/tradingview/archive/aoi_break_v86.pine` |
| `tools/tradingview/check_port.py` | `tools/tradingview/archive/check_port.py` |
| `tools/tradingview/check_port_v81.py` | `tools/tradingview/archive/check_port_v81.py` |
| `tools/tradingview/check_port_v82.py` | `tools/tradingview/archive/check_port_v82.py` |
| `tools/tradingview/check_port_v83.py` | `tools/tradingview/archive/check_port_v83.py` |
| `tools/tradingview/check_port_v84.py` | `tools/tradingview/archive/check_port_v84.py` |
| `tools/tradingview/eq_break_method_v1.pine` | `tools/tradingview/archive/eq_break_method_v1.pine` |
| `tools/tradingview/eq_break_v17_exec1m.pine` | `tools/tradingview/archive/eq_break_v17_exec1m.pine` |

`tools/tradingview/` は、現行のインジケーター（`eq_break_r6_exec1m.pine`）とその照合だけを残し、ほかの版は `tools/tradingview/archive/` に移した。
