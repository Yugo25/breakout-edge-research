# アルゴリズムと検証方法の仕様

コードが「何を、なぜ、どう」計算するかを書いた仕様書。コードを読まなくても、ここから同じものを作り直せることを目指す。研究をまたいで使うものはここに、研究の中だけで使うものは各研究のフォルダ（[`studies/`](../../studies/)）に置く。

状態：**現行**＝いまの候補で使っているもの／**固定**＝研究で固定した版（変えるときは検証をやり直す）／**履歴**＝後の版に引き継いだもの。

## 1h EQ ブレイク手法（現行の候補：R6＋eq17）

| 文書 | 内容 | 状態 | 実装 |
|---|---|---|---|
| [eq-rebound.md](./eq-rebound.md) | **1h の検出 rebound-v6（R6）**：反発スイングの Equal High/Low とその確定ブレイク | 現行（2026-11-18 固定） | `src/breakout/eqrebound.py` |
| [exec-1m-v2.md](./exec-1m-v2.md) | **1分足の執行**：v2・v2.1・**eq17**（1分足に v1.7 の EQ 検出）・**r6m**（1分足に R6）。SL・TP・管理・見送り | 現行（eq17・r6m） | `src/breakout/exec_ltf.py` |
| [eq-break-method-v1.md](./eq-break-method-v1.md) | 手法の規則書 第1.0〜1.7版：1h の Equal Highs/Lows（v1.7 の検出）、1分足のきっかけ、SL・TP・見送り。eq17 はここの 1h の検出を1分足に当てる | 一部現行（EQ 検出・TP・管理） | `src/breakout/eqlevel.py`、`exec_ltf.py` |
| [exec-4h-5m.md](./exec-4h-5m.md) | 4h 足のブレイク＋5分足の執行（時間の尺度を4倍にした試行） | 試行 | `exec_ltf.py` |
| [exec-1m.md](./exec-1m.md) | 1分足の執行の最初の案（v0.1） | 履歴（規則書に引き継いだ） | — |

## AOI（反応が集まっている価格帯）の検出

| 文書 | 内容 | 状態 | 実装 |
|---|---|---|---|
| [aoi-detection.md](./aoi-detection.md) | AOI の検出とブレイク事象。第6版（RP-001〜003）・第7版（RP-004 以降）。規則、パラメータ、判定による版の経緯、限界 | 固定 | `src/breakout/aoi.py` |
| [aoi-v86.md](./aoi-v86.md) | AOI 第8.6版の候補：ヒゲ先の線、見送りの印、5分足の執行 | 履歴（探索で終了） | `studies/06-aoi-v8-detection/pipeline/v86.py` |

## 成果と検証の方法（共通）

| 文書 | 内容 | 実装 |
|---|---|---|
| [outcome-rules.md](./outcome-rules.md) | 売買の成果（エントリー・SL・+1R/+2R 到達・Net R） | `src/breakout/outcomes.py` |
| [features.md](./features.md) | ブレイク足の指標と共変量（RP-001） | `src/breakout/features.py` |
| [journal-5m-entry.md](./journal-5m-entry.md) | 実トレード記録の分析用：ブレイク足の形と5分足の確認エントリー | `studies/05-trade-journal/pipeline/common.py` |
| [validation-methods.md](./validation-methods.md) | 検証の方法（先読みの検査、本人による判定、ランダムとの比較、ブートストラップ、期間の分割、回帰テスト） | `tools/`、`tests/`、`studies/*/pipeline/` |

## 共通の約束

- **時刻**：すべて UTC。時間帯の区分だけ NY時間を使う。
- **ATR**：1h足の ATR(14)（真の値幅の単純平均）。判定には判定時点 t（ブレイク足の1本前）の値を使う。
- **向き**：仕様は上抜け（買い）で書き、下抜け（売り）は上下を反転する。
- **先読みなし**：判定時点までのデータだけを使う。成果だけが、ブレイク足より後のデータを使う。
- **変えるとき**：仕様を先に直し、版を上げ、変えた理由を [決定の記録](../decision-log.md) に書く。固定した版を変える場合は、その研究の検証プロトコルに従って検証をやり直す。
