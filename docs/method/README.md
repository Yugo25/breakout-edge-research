# 手法（method）

研究の結果を、手法として使える形にまとめた文書。研究の細部は [`studies/`](../../studies/)、アルゴリズムの仕様は [`docs/algorithms/`](../algorithms/)。

| 文書 | 中身 | 状態 |
|---|---|---|
| [`discretionary-manual.md`](discretionary-manual.md) | 裁量で入るときの手順書：理論、判断の流れ、各ステップの基準、見送り条件 N1〜N12、採点（11点）とチェックリスト、採点に入れないもの、記録と検証の決め方 | 第1版（2026-12-09）。前向きの記録で確かめる |
| [`theory-model.md`](theory-model.md) | 注文の在庫モデル：押し出し δ、P(+k が −k より先) ＝ ½ + δ/2k、E[R] ＝ (δ − c)/s。予測 P1〜P11 とこれまでの結果 | 仮説（2026-12-05、12-09 に結果を追記） |

機械で検出して執行する版（EQ Break R6 / exec 1m）は、[`docs/algorithms/eq-rebound.md`](../algorithms/eq-rebound.md)・[`exec-1m-v2.md`](../algorithms/exec-1m-v2.md) と [`tools/tradingview/`](../../tools/tradingview/) にある。
