# RP-001 のコード

研究計画 [RP-001](../../docs/research-plans/001-aoi-breakbar-sem.md)、[検証プロトコル](../../docs/research-plans/001-protocol.md) の実装。

| ファイル | 内容 |
|---|---|
| `detect_aoi.py` | AOI（反応が集まっている価格帯）を検出し、そのブレイク事象を作る。`--check 50` で先読みの検査 |
| `outcomes.py` / `test_outcomes.py` | 1件の売買の成果（+1R・+2R到達、Net R、到達幅、逆行幅率）の計算と、その検査（13ケース） |
| `build_table.py` | 事象テーブル（AOI・ブレイク足・共変量・成果）を作る。成果は探索期間だけ計算する → `events_table.csv`（gitの管理外） |
| `baseline.py` | 条件をそろえたランダムな足（1事象あたり5本）の成果 → `baseline_table.csv`（gitの管理外） |
| `stage1_summary.py` | 段階1の集計 → `stage1_summary.out` |
| `review/make_round.py` | AOI判定（段階0）の出題を作る。探索期間からランダムに選ぶ（乱数シード固定） |
| `review/template.html` / `review/build_page.py` | 判定ページの雛形と、出題データを埋め込んでページを作るスクリプト |
| `review/round<N>_items.json` | 第N回の出題（チャートのデータのみ） |
| `review/round<N>_key.csv` | 第N回の出題と事象の対応・特徴量。判定が終わるまで見ない |
| `review/round<N>.html` | 第N回の判定ページ |
| `review/round<N>_answers.csv` | 第N回の回答（判定・理由・メモ） |
| `aoi_review_log.csv` | AOI判定の各回のまとめ（検出の版・結果・変更点） |

## 再現

```bash
python3 stats/rp001/detect_aoi.py --check 50          # → stats/rp001/aoi_events.json（gitの管理外）
python3 stats/rp001/review/make_round.py --round 1
python3 stats/rp001/review/build_page.py --round 1
```

## AOI判定の記録

| 回 | 日付 | 件数 | 判定ページ | 結果 |
|---|---|---|---|---|
| 1 | 2026-11-05 | 30 | (private page) （非公開） | 呼べる 25件（83%）。反応の見落としを指摘された |
| 2 | 2026-11-05 | 4（中止） | (private page) （非公開） | 第2版の定義が不適切との判定で中止。第1版を土台に第3版を作成 |
| 3 | 2026-11-05 | 30 | (private page) （非公開） | 呼べる 28件（93%）。有効性を実体で判定する第4版に改訂 |
| 4 | 2026-11-05 | 3（中止） | (private page) （非公開） | 実体でのブレイクによるリセットを反映するため中止 |
| 5 | 2026-11-05 | 50（最終確認） | (private page) （非公開） | 呼べる 50件（100%）。段階0を通過し、第6版で定義を固定 |
