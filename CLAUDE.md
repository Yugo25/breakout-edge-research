# このリポジトリで作業するときのルール

このリポジトリは、1h足のブレイクアウト手法に統計的な優位性があるかを検証する研究で、最終的にポートフォリオとして公開する。**完成したプロジェクトとして第三者が読むこと**を常に意識し、試行錯誤の過程・各ステップのアルゴリズム・検証方法を、整理して残す。

## 構成

| 場所 | 置くもの |
|---|---|
| `README.md`・`README.ja.md` | 全体の概要（英語・日本語）。主な発見と現行の候補を最新に保つ |
| `docs/method/` | 手法として使う形の文書：裁量の手順書（`discretionary-manual.md`）と理論モデル（`theory-model.md`）。研究の結論が変わったら、採点の根拠と記号（A・A*・B・T・R・×）を合わせて直す |
| `docs/report/` | 英語の技術レポート（`technical-report.md` と PDF）。原本は claude.ai の Doc「Testing my own trading edge」。直したら Markdown に書き出してここを置き換え、`build_pdf.sh` で PDF を作り直す。結論や数字が変わったら README と合わせて直す |
| `docs/overview/` | 成果のまとめ（`summary.md`）と、時点ごとのまとめ |
| `docs/algorithms/` | アルゴリズムと検証方法の仕様書。コードを読まなくても作り直せる粒度で書く。`README.md` に状態（現行・固定・履歴）を書く |
| `docs/research-process.md` | 研究の単位・期間の分割・事前登録の決まり |
| `docs/decision-log.md` | 決めたことと、その理由・決定者 |
| `studies/<番号>-<名前>/` | 研究ごとに1つ。`README.md`（問い・結論・ファイル）、`plan.md`（研究計画。あれば `protocol.md`）、`pipeline/`（実行スクリプト。`run_all.sh` で作り直せること）、`results/`（公開する結果・判定の記録・`trials.csv`）、`reports/`（日付付きのレポート）、論文があれば `paper/`。一覧は `studies/README.md` |
| `src/breakout/` | 研究をまたいで使うライブラリ（AOI・EQ の検出、執行、成果、特徴量、期間） |
| `tools/` | 判定ページ（`expert-review/`）、TradingView のインジケーター（`tradingview/`。現行版だけを直下に、前の版は `archive/`）、MT5 の EA（`mt5/`） |
| `tests/` | 検査（`python3 -m pytest`） |
| `data/` | 価格データ（`data/README.md`） |
| `work/` | 作り直せる中間ファイル（git の管理外） |
| `studies/00-early-exploration/` | RP-001 より前の分析。履歴として残し、変更しない |

新しい研究は `studies/` に次の番号でフォルダを作る。研究の中のパスは、リポジトリの直下からの書き方（`studies/09-eq-break-method/results/...`）で書く。

## 守ること

1. **アルゴリズムを変えるとき**は、この順で進める：仕様書（`docs/algorithms/`）の規則と版の経緯 → コード → 検査（新しい規則には新しい検査）→ 回帰テストの指紋（固定した版を変えた場合のみ）→ 研究計画・検証プロトコルの変更履歴 → 研究の `README.md`・全体の `README` とまとめ（結論が変わる場合） → `docs/decision-log.md`。
2. **固定した定義を変えたら**、検証プロトコルに従って検証（段階0など）をやり直す。
3. **確認期間・保留期間の成果は、事前登録をコミットするまで計算しない**（`src/breakout/splits.py` の区分。研究ごとの `OUTCOME_SPLITS` があればそれも）。
4. **探索で試した設定**は、結果の良し悪しにかかわらず `studies/<研究>/results/trials.csv` に記録する。
5. **本人が決めたこと**は、その場で `docs/decision-log.md` に理由と一緒に残す。うまくいかなかった案や破棄した版も消さずに、経緯として書く。
6. **コミットの前に** `python3 -m pytest` を通す（速い検査だけなら `-m "not slow"`）。整理や高速化で結果が変わらないことは、回帰テストで確かめる。
7. **乱数**はシードを固定し、結果を再現できるようにする。

## 書き方

- 文書は日本語。専門用語は、初出で平易な言葉を添える。コミットメッセージは英語。
- 例外（公開版の読み手のため）：`src/breakout/` のコメント・docstring は英語で書き、型ヒントを付ける（`mypy` が通ること）。全体の `README.md` と、主な研究（01・04・13・18）の README 冒頭の English summary は英語。出力に使うラベル（`exec_ltf` の skip など）は日本語のまま変えない。
- 数字には、件数・信頼区間・どの期間のデータかを添える。
- 結果は、良くても悪くても同じ形で報告する。
- 価格データの取得は、TradingView なら OANDA のフィード（`OANDA:<銘柄>`）を使う。RP-001 の標準データは Dukascopy（`data/README.md`）。
