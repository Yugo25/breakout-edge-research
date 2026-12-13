# 18 RP-015：強い足・浅い越えで、確定直後に入る取引はスプレッドを払って残るか（2026-12-09）

## English summary

**Question.** RP-014 found the strongest remaining bias: strong break bars that overshoot the level only slightly, relative to the level's size (57.6% in the break direction over the next 2 hours, exploration data). Before spending sealed data on it, does that bias survive the spread when traded? Markets: XAUUSD, EURUSD and S&P 500, exploration periods only ([plan](plan.md), commit `7f7ab7b`).

**Result: no.**

| Main entry (E1): open of the first 1-minute bar after the close, stop/target ±0.7 ATR, 120 min | mean R (95% CI), 612 trades |
|---|---|
| Before the spread | +0.126R (+0.047 to +0.199) |
| After the spread | −0.071R (−0.144 to +0.001) |

- The pre-cost +0.126R is close to what the theory model predicts: δ̂ 0.106 ATR ÷ 0.7 ATR stop ≈ +0.15R ([theory model](../../docs/method/theory-model.md)). The bias is real in this data, but smaller than the cost.
- The spread cost averaged 0.198R, about 1.35 times its nominal share of R (0.146). With tight stops and targets, small moves around the entry make you pay more than the quoted spread.
- Entering with the 1-minute triggers instead (eq17, v1.7) did not help: −0.093R and −0.032R after costs.

## 日本語

**問い**：RP-014 の偏り（強い足・EQ の規模に比べ浅い越えで、確定後2時間 57.6%）を、封をした新しい銘柄で確かめる前に、探索期間の中で取引の形にしてスプレッドを払っても残るかを確かめた。

**結論（探索期間）：残らない。** 主の数（SL・TP ±0.7ATR、120分、確定直後の1分足の始値で入る）は **−0.071R（95% 区間 −0.144〜+0.001、612取引）** で、計画の基準（下限 > 0）を満たさなかった。

| 群 G（強い足・rel ≤0.304）の E1 | 平均 R（95% 区間） |
|---|---|
| スプレッドを払う前 | +0.126R（+0.047〜+0.199） |
| スプレッド込み | −0.071R（−0.144〜+0.001） |

- 払う前の +0.126R は、理論モデルの見込み（δ̂ 0.106ATR ÷ SL 0.7ATR ≈ +0.15R）に近い。偏りはあるが、スプレッドの方が大きい。
- スプレッドによる目減りは平均 0.198R で、1取引あたりのスプレッド÷R の平均 0.146 の約1.35倍だった。SL・TP が近いと、入値の近くの細かい値動きで、名目より多く払う。
- 副：SL をブレイク足の外に置く広い出口（E2）は +0.014R（−0.038〜+0.070）。期間では 2025〜2026 が +0.071R（103取引、区間は 0 を含む）。
- この規則では、封をした新しい銘柄は使わない。

## 追記：1分足の執行（eq17）で入ると（計画 v0.2）

同じ群 G に、いまの1分足の執行 eq17（確定から30分以内に1分足の EQ のブレイクで入る）を当てると、**スプレッド込み −0.093R（95% −0.240〜+0.053、242取引）、払う前 +0.044R**。入れたのは事象の 39% だけ。確定直後に入る E1（払う前 +0.126R）より悪く、群 G でない強い足（−0.086R）や R6 すべて（−0.130R）とも変わらない。1分足の EQ を待つあいだに、偏りの大半が消えている。詳しくは `results/summary_eq17.md`。

## 追記：手法 v1.7 の1分足のきっかけ（v17）で入ると（計画 v0.3）

規則書 第1.3〜1.7版の1分足のきっかけ（確定の90分前からの1分足の Equal High を、確定から30分以内に終値で抜けた足で入る）を同じ群 G に当てると、**スプレッド込み −0.032R（95% −0.169〜+0.111、296取引）、払う前 +0.097R**。基準は満たさない。ただし、1分足の執行の中ではいちばん良く、同じ v17 で群 G でない強い足（−0.160R）や R6 すべて（−0.140R）より約 0.11〜0.13R 高い。v2.1 は −0.166R。詳しくは `results/summary_v17.md`。

## ファイル

| 場所 | 中身 |
|---|---|
| [`plan.md`](plan.md) | 研究計画（結果を見る前にコミット、`7f7ab7b`） |
| [`reports/2026-12-09-rp015-close-entry-trades.md`](reports/2026-12-09-rp015-close-entry-trades.md) | レポート |
| `pipeline/run.py` | 取引の結果（E1〜E3、スプレッド込み・払う前。`work/rp015/`） |
| `pipeline/analyze.py` | 平均 R と区間 |
| `pipeline/analyze_eq17.py` | 追記 v0.2：群 G に eq17・r6m の執行（RP-009 の取引を絞る） |
| `pipeline/run_exec_v17.py`・`analyze_exec_v17.py` | 追記 v0.3：群 G に v1.7 のきっかけ（v17）と v2.1 |
| `pipeline/run_all.sh` | 作り直す（約1分） |
| `results/` | `summary.md`・`trials.csv` |
