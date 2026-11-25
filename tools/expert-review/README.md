# 専門家による判定ページ

機械が検出したAOIを、トレーダー本人がチャートで1件ずつ判定するためのページを作る。手順・通過基準・限界は [検証の方法 §2](../../docs/algorithms/validation-methods.md#2-専門家による判定とフィードバック)。

| ファイル | 内容 |
|---|---|
| `make_round.py` | 事象からランダムに出題する（乱数シード固定）。前の回の事象と、実トレードの分析で見た期間（`--seen-from` 以降）は除く → `round<N>_items.json`（チャートのデータ）、`round<N>_key.csv`（出題と事象の対応。判定が終わるまで見ない） |
| `template.html` | 判定ページの雛形。ブレイク足までのチャート、AOIの価格帯、「呼べる／呼べない／迷う」・理由のタグ・メモの入力。回答はページの保存先に自動保存される |
| `build_page.py` | 出題データを雛形に埋め込み、`round<N>.html` を作る。`--kind break` でブレイク判定用の問い・選択肢・タグに差し替える |
| `make_compare_round.py`・`template_compare.html` | AOI 第8版の探索：同じ場面で第7版の帯と第8版の候補の線を「線A・線B」（どちらがどの版かは乱数で決め、ページには書かない）として並べ、どちらがふさわしいかを答える。出力は `studies/06-aoi-v8-detection/results/compare_review/` |
| `make_v81_round.py` | AOI 第8.1版・第8.2版の候補（`--version`）（`studies/06-aoi-v8-detection/pipeline/tip_aoi.py`）の探索の判定。これまでの判定で見た足の前後24本を除いた探索期間の事象から、買い・売り半数ずつ。`template.html` の文言と理由のタグを差し替える。出力は `studies/06-aoi-v8-detection/results/v81_review/` |
| `make_poke_round.py` | AOI 第8.2版の探索：線を少し越えて引けた足で、AOI が終わったと見るか。出力は `studies/06-aoi-v8-detection/results/poke_review/` |
| `make_return_round.py` | AOI 第8.2版の探索：久しぶりに戻ってそのまま抜けた形を、AOI のブレイクと見るか。出力は `studies/06-aoi-v8-detection/results/return_review/` |
| `make_entry_round.py` | 1h の確定ブレイクのあと、5分足のスイング抜け（k=3）で入る場面を、1件ずつ検討する。上に1時間足、下に5分足（ブレイク足の前1時間〜入る足）。入った後は伏せる。勝ちと負けを条件の近いものどうしで対にして出す。テンプレートは `template_entry.html`。出力は `studies/06-aoi-v8-detection/results/entry_review/` |
| `make_v85_round.py` | AOI 第8.5版の準備：第8.4版の確定ブレイク（XAUUSD・EURUSD）を、はみ出し × 離れた深さの 2×2 から同じ数ずつ選び、区分を伏せて「強い・中くらい・弱い」で評価する。出力は `studies/06-aoi-v8-detection/results/v85_review/` |
| `make_break_round.py` | ブレイク判断のすり合わせ（RP-003 §5b）の出題。AOIを初めて終値で越えた足を、抜け幅の5段階から同じ数ずつ選ぶ |

```bash
python3 tools/expert-review/make_round.py --round <N> --n 30 [--events work/rp001/aoi_events.json] [--dir studies/01-rp001-aoi-breakbar-sem/results/stage0_review]
python3 tools/expert-review/build_page.py --round <N> [--dir studies/01-rp001-aoi-breakbar-sem/results/stage0_review]
```

```bash
# ブレイク判定（RP-003 §5b）。先に python3 studies/03-rp003-break-confirmation/pipeline/detect_variants.py --k 0.0
python3 tools/expert-review/make_break_round.py --round <N> --per-bin 6
python3 tools/expert-review/build_page.py --kind break --round <N>
```

回答は保存先から `round<N>_answers.csv` に書き出し、各回のまとめを `review_log.csv` に追記する。
