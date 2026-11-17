# アルゴリズムと検証方法の仕様

コードが「何を、なぜ、どう」計算するかを書いた仕様書。コードを読まなくても、ここから同じものを作り直せることを目指す。

| 文書 | 内容 | 実装 |
|---|---|---|
| [aoi-detection.md](./aoi-detection.md) | AOI（反応が集まっている価格帯）の検出と、そのブレイク事象。規則、パラメータ、版の経緯、限界 | `src/breakout/aoi.py` |
| [features.md](./features.md) | ブレイク足の指標と共変量 | `src/breakout/features.py` |
| [outcome-rules.md](./outcome-rules.md) | 売買の成果（エントリー・SL・+1R/+2R到達・Net R） | `src/breakout/outcomes.py` |
| [aoi-v86.md](./aoi-v86.md) | AOI 第8.6版の候補（探索中）：ヒゲ先の線、見送りの印（刈り取り・中抜け）、5分足の執行（1h ブレイク足の高値の実体抜け） | `pipelines/aoi_v8/v86.py` |
| [exec-1m.md](./exec-1m.md) | 1分足の執行 第1版の候補（案 v0.1）：考え方と事例の読み取り。実装できる形の規則は [手法の規則書](../method/1h-eq-break-method.md) に引き継いだ | `src/breakout/exec_ltf.py` |
| [../method/1h-eq-break-method.md](../method/1h-eq-break-method.md) | **1h EQ ブレイク手法 第1.3版の候補**：1h の Equal Highs/Lows の確定ブレイク → 1分足の Equal Highs/Lows の実体抜け → SL・TP・見送りの規則（手法の全体を1つの文書に） | `src/breakout/eqlevel.py`、`src/breakout/exec_ltf.py`、`pipelines/method_v1/` |
| [journal-5m-entry.md](./journal-5m-entry.md) | 実トレード記録の分析用：ブレイク足の形（髭の割合など）と、5分足の確認エントリー（探索のための規則） | `pipelines/journal/common.py` |
| [validation-methods.md](./validation-methods.md) | 検証の方法（先読みの検査、専門家による判定、ランダムとの比較、ブートストラップ、期間の分割、回帰テスト） | `tools/`、`tests/`、`pipelines/` |

## 共通の約束

- **時刻**：すべて UTC。時間帯の区分だけ NY時間を使う。
- **ATR**：1h足の ATR(14)（真の値幅の単純平均）。判定には判定時点 t（ブレイク足の1本前）の値を使う。
- **向き**：仕様は上抜け（買い）で書き、下抜け（売り）は上下を反転する。
- **先読みなし**：判定時点までのデータだけを使う。成果だけが、ブレイク足より後のデータを使う。
- **変えるとき**：仕様を先に直し、版を上げ、変えた理由を [決定の記録](../decision-log.md) に書く。固定した版を変える場合は、その研究の検証プロトコルに従って検証をやり直す。
