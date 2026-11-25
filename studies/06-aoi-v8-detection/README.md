# 06 AOI 検出 第8版：本人の判断に近い線と、5分足の執行（探索、2026-11-09〜11）

TradingView のインジケーターに本人がフィードバックを書き、それを規則にする繰り返しで、AOI の検出を第8.1〜8.6版の候補まで作り直した。XAUUSD に加えて EURUSD でも確かめ、5分足を執行足にした入り方を広く試した。

## 結論

- 定義を本人の判断に近づけても、機械で拾ったブレイクすべてに入る形では優位性は見えない（第8.4版 RR 1:1：−0.065R、95% 区間 −0.123〜−0.010、1,175件）。
- **損の正体はコスト。** コストなしでは +0.012R（−0.045〜+0.068）。ブレイク足の終値から ±1ATR のどちらに先に届くかは 49.8%。
- AOI のブレイクは「方向」ではなく「動きの大きさ」を当てている（24本の値幅がランダムな足より 0.80×ATR 大きい）。
- AOI の質の特徴量16個は値動きを予測しない（学習に使っていない年の AUC 0.47〜0.49）。
- 5分足の入り方 1,592通りのうち、コスト込みで区間の下限が 0 を上回ったものは0。
- 本人の執行の形（第8.6版）も 1,418取引・−0.095R（−0.161〜−0.028）。

## ファイル

- レポート（日付順）：[第8版の試作](reports/2026-11-09-aoi-v8-prototype.md)・[v8.2 の RR](reports/2026-11-09-aoi-v82-rr-backtest.md)・[v8.4 の診断](reports/2026-11-10-aoi-v84-diagnosis.md)・[EURUSD と線の検証](reports/2026-11-10-aoi-v84-eurusd-and-line-test.md)・[5分足の執行](reports/2026-11-10-aoi-v84-exec-5m.md)・[v8.5](reports/2026-11-10-aoi-v85-candidate.md)・[v8.6](reports/2026-11-11-aoi-v86-candidate.md)・[確定後の続き](reports/2026-11-11-continuation-after-1h-break.md)
- 仕様：[`docs/algorithms/aoi-v86.md`](../../docs/algorithms/aoi-v86.md)
- `feedback/`：インジケーターへの本人のフィードバックの記録（`log.md`・`labels.csv`）
- インジケーター：`tools/tradingview/archive/aoi_break_v7.pine`〜`aoi_break_v86.pine`
