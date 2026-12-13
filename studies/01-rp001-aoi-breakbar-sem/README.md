# 01 RP-001：AOI とブレイク足の特徴は、ブレイク後の値動きを予測するか（完了）

## English summary

**Question.** Do features of the level (AOI: number of reactions, how tightly they cluster) and of the break bar (size, wicks, penetration) predict what price does after a 1-hour breakout? XAUUSD 1h, Dukascopy, 2015 onward; procedure and pass criteria fixed before outcomes were computed ([plan](plan.md), [protocol](protocol.md)).

**What was done.**
- Built an AOI detector and validated it against the trader's own ratings in five rounds (117 cases); it was frozen when all 50 unseen cases were rated "a valid AOI".
- Stage 2: a pre-registered measurement model (R, lavaan) for latent "AOI strength" and "break-bar strength".
- Stage 4: out-of-year prediction of +1R and of extension with 9 features and the AOI x break-bar interaction.
- 1,735 breaks were compared with matched random bars (same year, hour, direction and risk size).

**Result.**
- The breaks cannot be told apart from matched random bars: +1R hit rate +2.1 points (95% CI −0.8 to +4.8); expected value at a 1R target −0.087R after costs.
- AOI indicators do not form one "strength" factor (reactions vs tightness r = −0.578), so the latent model failed its pre-set criteria.
- Prediction on held-out years did not improve, so the stage-4 gate was not passed.
- The apparent effect of break-bar size is arithmetic: the stop is placed at the bar's far end.

The full write-up is the [paper](paper/paper.md) (in Japanese, [PDF](paper/paper.pdf)).

## 日本語

XAUUSD 1h 足（Dukascopy 2015〜）で、AOI の強さ（反応回数・密集度など）とブレイク足の強さ（大きさ・ヒゲ・抜け幅）を測り、+1R 到達と「伸び」を予測できるかを、結果を見る前に手順を固定して確かめた。**この研究の第一段階の成果で、論文にまとめた。**

**論文：** [AOIとブレイク足の価格の痕跡は、ブレイク後の値動きを予測するか](paper/paper.md)（[PDF](paper/paper.pdf)）

## 結論

- AOI の検出アルゴリズムを、本人の判定（5回・計117件）で妥当性を確かめて固定した（未見の50件すべて「AOI と呼べる」）。
- ブレイク 1,735件の成績は、条件をそろえたランダムな足と区別できない（+1R 到達率の差 +2.1ポイント、95% 区間 −0.8〜+4.8。TP 1R の期待値 −0.087R）。
- AOI の指標どうしは1つの「強さ」にまとまらず（反応回数と密集度は r = −0.578）、潜在変数にならなかった（段階2）。
- 9指標と AOI × ブレイク足の交互作用を入れても、学習に使っていない年の予測は改善しない（段階4・v0.7 の関門を通過せず）。
- ブレイク足の大きさの見かけの効果は、SL の位置による計算上の関係だった。

## ファイル

- [研究計画](plan.md)（v0.1〜v0.7 の改訂履歴つき）・[検証プロトコル](protocol.md)
- レポート：[段階1](reports/2026-11-05-rp001-stage1.md)・[段階2](reports/2026-11-06-rp001-stage2.md)・[段階4の関門](reports/2026-11-06-rp001-stage4-gate.md)・[v0.7](reports/2026-11-06-rp001-stage4-v07-extension.md)
- `pipeline/run_all.sh`：検出から段階4まで（段階2には R と lavaan が必要）。AOI の判定の記録は `results/stage0_review/`
- 図と事象のチャートでたどるまとめ：`results/overview.html`（ダウンロードしてブラウザで開く）
