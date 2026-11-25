# RP-004 結果レポート：続伸するブレイクの形（段階0〜2）

日付：2026-11-08　対象：XAUUSD 1h足（Dukascopy）、AOI検出の第7版、探索期間のみ

## 要点

1. **ブレイクの定義を第7版にした**：RP-003 で本人の判断と 89% 一致した規則（終値が帯の端を越え、かつAOIの価格から 0.32×ATR 以上）を既定にした。AOI判定（段階0のやり直し）は 42/50（84%）で通過。第6版にない帯（約9%）は 10/15（67%）と弱い。
2. **2段目（続伸する形か）の2択の規則は作れなかった**：6回・200件の判断で、境目の足では本人の判断も揺れた（同じ足の再出題で同じ答え 6/15）。最終確認では R4（ヒゲ ≥ 2×抜け幅、または実体 < 0.2×ATR）が一致 76%・κ 0.51 で不通過。
3. **形の点数は本人の判断の順序を再現した**：ヒゲ ÷ 抜け幅と実体の大きさを、本人の判断140件で重み付けした点数（交差検証 AUC 0.80、未見30件の確認 AUC 1.00・順位相関 0.63）。
4. **しかし、形の点数はブレイク後の伸びを予測しなかった**：探索期間 1,571件で、logit(点数) の傾き +0.004（95%区間 −0.050〜+0.055）。点数の最低5分位 41.6%、最高5分位 44.3%。ランダムな値動きの目安は約44%。

![形の点数の5分位ごとの fx_win](../results/stage2_quintiles.png)

## 記録

- 研究計画：[studies/04-rp004-break-quality/plan.md](../plan.md)
- 判定の記録：[studies/04-rp004-break-quality/results/stage0_review/](../results/stage0_review/)、[studies/04-rp004-break-quality/results/quality_review/](../results/quality_review/)
- 段階2：[studies/04-rp004-break-quality/results/stage2_describe.out](../results/stage2_describe.out)
- 試した設定：[studies/04-rp004-break-quality/results/trials.csv](../results/trials.csv)
