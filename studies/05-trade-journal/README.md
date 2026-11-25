# 05 実トレード記録の見直し（探索、2026-11-08）

Notion の Trading Journal の41件（2026-10-04〜11-05）と画像を見直し、本人の2つの仮説（勝つブレイク足は大きく、進行方向のヒゲが少ない／ブレイク足の極値を5分足の実体で越えてから入ると良い）を、実トレード・17銘柄の機械の事象・XAUUSD の長期データで確かめた。

## 結論

進行方向のヒゲは仮説と同じ向き（ヒゲが足の25%以上の9件は2勝、未満の32件は16勝）だが、件数が少なく偶然と区別できない（Fisher p = 0.25）。足の大きさは、どのデータでも関係が見えない。

- [レポート](reports/2026-11-08-journal-analysis.md)・規則 [`docs/algorithms/journal-5m-entry.md`](../../docs/algorithms/journal-5m-entry.md)・`pipeline/run_all.sh`
