# 13 RP-010：1h の EQ ブレイクは、1h 足の値動きに偏りを生むか（2026-12-04）

## English summary

**Question.** After a confirmed 1-hour break of an R6 equal-high/low level, does price move +1 ATR in the break direction before −1 ATR more often than after 1-hour bars without a break (Q1)? Is any difference explained by the bar simply closing strongly in that direction (Q2)? Markets: XAUUSD, EURUSD and S&P 500.

**What was done.** The comparison was run on the exploration periods first. Because it met the plan's criteria, the definitions were frozen, and the confirmation test was pre-registered ([plan](plan.md), commit `809e7e4`; [protocol](protocol.md), commit `47c8d58`). That test was run once on the sealed 2023-24 data.

**Result: not replicated.**

| | after a break | non-break bars | difference |
|---|---|---|---|
| Exploration | 52.5% (3,189) | 50.0% | +2.5 pt (97.5% CI +0.4 to +4.5) |
| **Confirmation, pre-registered** | **46.4% (580)** | 50.0% | **−3.7 pt (95% CI −7.9 to +0.7)** |

In the confirmation data, no threshold (±0.5 to 2 ATR), symbol or break-feature subgroup shows a bias. The exploration difference most likely came from searching across many cuts, or from that particular period. Full report: [reports/2026-12-04-rp010-full-report.md](reports/2026-12-04-rp010-full-report.md).

## 日本語

**問い**：R6 の 1h の確定ブレイクのあと、抜けた方向に動く確率は、ブレイクのない 1h 足より高いか（Q1）。その差は「その向きに強く閉じた足」であることで説明できるか（Q2）。RP-009（1分足の執行では区別できなかった）を、執行を通さず 1h 足の値動きで、すべてのブレイクを使って問い直した。

**やったこと**：XAUUSD・EURUSD・S&P 500 で、探索期間（R6 のブレイク 3,348件）で比べ、基準を満たしたので定義を固定して事前登録し、確認期間（2023〜2024年、616件）で一度だけ検定した。成果 Y1＝+1ATR が −1ATR より先に来るか（24本以内）。

**結論：確認期間で再現しなかった。** R6 の 1h の確定ブレイクに、頼れる方向の偏りがあるとは言えない。

| Y1 | ブレイクの後 | ブレイクのない足 | 差 |
|---|---|---|---|
| 探索期間 | 52.5%（3,189） | 50.0% | +2.5pt（97.5% +0.4〜+4.5）。強く閉じた足と比べても +2.2pt |
| **確認期間（事前登録）** | **46.4%（580）** | 50.0% | **−3.7pt（95% −7.9〜+0.7）。H1 は通らない** |
| 合わせて（記述） | 51.5%（3,769） | 50.0% | +1.5pt（−0.1〜+3.3） |

- 確認期間では、閾値（±0.5〜2ATR）・銘柄・ブレイクの特徴の層のどれで見ても偏りが見えない。探索期間で良く見えた層（押しが深い、形成が長い など）も確認期間では 44〜46%。
- 検出の中身（線・ブレイク足の形）は2つの期間で同じ。
- 探索期間の差は、多くを試した中で大きく出すぎていたか、時期に依存したとみる。

## ファイル

| 場所 | 中身 |
|---|---|
| [`reports/2026-12-04-rp010-full-report.md`](reports/2026-12-04-rp010-full-report.md) | **総合レポート**（方法・検出結果・探索・確認・詳しい分析・考察） |
| [`plan.md`](plan.md) | 研究計画（結果を見る前にコミット、`809e7e4`） |
| [`protocol.md`](protocol.md) | 確認期間の事前登録（`47c8d58`） |
| [`reports/2026-12-04-rp010-1h-break-bias.md`](reports/2026-12-04-rp010-1h-break-bias.md) | 探索期間だけの段階のレポート（経緯） |
| `pipeline/run.py` | すべての 1h 足×向きに、ブレイクの印と Y1・Y2・R24 を出す（`--split confirm` で確認期間） |
| `pipeline/analyze.py`・`robust.py` | 探索期間の比較・頑健性 |
| `pipeline/confirm.py` | 確認期間の検定（事前登録のとおり） |
| `pipeline/detail.py` | 詳しい分析と図（検出の一覧・年・閾値・平均の動き・層） |
| `pipeline/run_all.sh` | 作り直す |
| `results/` | `summary.md`・`robust.md`（探索）、`confirm.md`（確認）、`detail.md`・`fig_*.png`（詳しい分析）、`events.csv`（ブレイク 3,964件）、`trials.csv` |
| 検査 | [`tests/test_rp010.py`](../../tests/test_rp010.py) |
