# 04 RP-004：本人が「続伸する」と見るブレイクの形は、伸びを予測するか（探索）

## English summary

**Question.** The trader judges some breaks as "will follow through" from the candle's shape. Can that judgment be turned into a rule, and does it predict follow-through?

**What was done.** Six rating rounds (~200 judgments) aligned a two-way rule with the trader's answers. Some candles were shown again without saying so, to measure the trader's own consistency. A continuous shape score (wick ÷ penetration and body size) was then fitted to 140 judgments and frozen.

**Result.**
- No two-way rule passed the final check (76% agreement, κ 0.51). On borderline candles the trader's own answers varied: the same candle got the same answer in only 6 of 15 repeats.
- The shape score reproduced the order of the trader's judgments (cross-validated AUC 0.80; AUC 1.00 on 30 unseen cases).
- It did not predict follow-through: slope +0.004 (95% CI −0.050 to +0.055) over 1,571 exploration-period breaks.

The judgment was reproducible, but it carried no information about the outcome.

## 日本語

## 結論

- 続伸するかの2択の規則は作れなかった（境目の足では本人の判断も揺れ、同じ足の再出題で同じ答えは 6/15）。
- ヒゲ÷抜け幅と実体の大きさの「形の点数」は、本人の判断の順序を再現した（交差検証 AUC 0.80、未見30件で AUC 1.00）。
- しかし、形の点数はブレイク後の伸びを予測しなかった（探索期間 1,571件、傾き +0.004、95% 区間 −0.050〜+0.055）。

- [研究計画](plan.md)・[レポート](reports/2026-11-08-rp004-break-quality.md)・判定の記録 `results/stage0_review/`・`results/quality_review/`
