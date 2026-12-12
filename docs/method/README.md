# 手法（method）

研究の結果を、手法として使える形にまとめた文書。研究の細部は [`studies/`](../../studies/)、アルゴリズムの仕様は [`docs/algorithms/`](../algorithms/)。

| 文書 | 中身 | 状態 |
|---|---|---|
| [`discretionary-manual.md`](discretionary-manual.md) | 裁量で入るときの手順書：理論、判断の流れ、各ステップの基準、見送り条件 N1〜N12、採点（11点）とチェックリスト、採点に入れないもの、記録と検証の決め方 | 第1.1版（2026-12-12）。前向きの記録で確かめる |
| [`discussion-protocol.md`](discussion-protocol.md) | 裁量の相棒（Claude）の手順：本人が送るもの、速報の形、議論の決まり、事後のふり返り、記録の項目、議論の質の測り方、改善のループ | 第1版（2026-12-12） |
| [`partner-notes.md`](partner-notes.md) | 相棒メモ：本人の判断で分かっている癖、Claude の誤り、効いた問い、例外の台帳。20件ごとに直す | 2026-12-12 開始 |
| [`theory-model.md`](theory-model.md) | 注文の在庫モデル：押し出し δ、P(+k が −k より先) ＝ ½ + δ/2k、E[R] ＝ (δ − c)/s。予測 P1〜P11 とこれまでの結果 | 仮説（2026-12-05、12-09 に結果を追記） |

機械で検出して執行する版（EQ Break R6 / exec 1m）は、[`docs/algorithms/eq-rebound.md`](../algorithms/eq-rebound.md)・[`exec-1m-v2.md`](../algorithms/exec-1m-v2.md) と [`tools/tradingview/`](../../tools/tradingview/) にある。

議論のときの測定（手順書の数値・関門・採点を研究と同じ定義で出す）は [`tools/partner/measure.py`](../../tools/partner/measure.py)。
