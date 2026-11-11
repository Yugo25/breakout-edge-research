"""1hブレイク手法の検証で共通に使う部品。

| モジュール | 内容 | 仕様 |
|---|---|---|
| data | 価格データの読み込み、ATR | docs/algorithms/README.md |
| splits | 期間の分割（探索・確認・保留） | docs/research-plans/001-aoi-breakbar-sem.md §9 |
| aoi | AOI（反応が集まっている価格帯）の検出とブレイク事象 | docs/algorithms/aoi-detection.md |
| features | ブレイク足の指標、共変量 | docs/algorithms/features.md |
| outcomes | 売買の成果（+1R・+2R到達、Net R など） | docs/algorithms/outcome-rules.md |
| baseline | 条件をそろえたランダムな足 | docs/algorithms/validation-methods.md |
"""
