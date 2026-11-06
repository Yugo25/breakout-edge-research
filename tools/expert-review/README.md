# 専門家による判定ページ

機械が検出したAOIを、トレーダー本人がチャートで1件ずつ判定するためのページを作る。手順・通過基準・限界は [検証の方法 §2](../../docs/algorithms/validation-methods.md#2-専門家による判定とフィードバック)。

| ファイル | 内容 |
|---|---|
| `make_round.py` | 事象からランダムに出題する（乱数シード固定）。前の回の事象と、実トレードの分析で見た期間（`--seen-from` 以降）は除く → `round<N>_items.json`（チャートのデータ）、`round<N>_key.csv`（出題と事象の対応。判定が終わるまで見ない） |
| `template.html` | 判定ページの雛形。ブレイク足までのチャート、AOIの価格帯、「呼べる／呼べない／迷う」・理由のタグ・メモの入力。回答はページの保存先に自動保存される |
| `build_page.py` | 出題データを雛形に埋め込み、`round<N>.html` を作る |

```bash
python3 tools/expert-review/make_round.py --round <N> --n 30 [--events work/rp001/aoi_events.json] [--dir results/rp001/stage0_review]
python3 tools/expert-review/build_page.py --round <N> [--dir results/rp001/stage0_review]
```

回答は保存先から `round<N>_answers.csv` に書き出し、各回のまとめを `review_log.csv` に追記する。
