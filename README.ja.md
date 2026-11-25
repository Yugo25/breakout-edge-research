# 1h ブレイク手法：裁量のブレイクアウト手法に、統計的な優位性はあるか

[English README](README.md)

裁量で行っている手法「注文が溜まった価格の水準を、1時間足が実体で抜けて確定したら入る」に、取引コストを払っても残る優位性があるかを確かめるリポジトリ。本人の暗黙の判断を機械の規則にし、本人のブラインド判定で妥当性を確かめたうえで、2015〜2026年のデータで、結果を見る前に手順を固定し、確認用の年を残したまま検証した。

**現状（2026-11-25）：探索の段階を終えた。** 探索期間のデータでは、どの版もコストを超える優位性を示さなかった。いちばん可能性のある候補は **EQ Break R6 / exec eq17** で、これを固定して事前登録し、まだ一度も使っていない確認期間（2023〜2024年）に一度だけ当てるのが次の一手。

全体のまとめ：[`docs/overview/summary.md`](docs/overview/summary.md)

## 主な発見

数字はすべて探索期間（2015〜2022年、2025-01〜2026-04、2026-09〜11）のもので、括弧は 95% 信頼区間（日単位のブートストラップ）。断りがなければスプレッド込み。

1. **1h の確定ブレイクのあと、抜けた方向に動く確率はほぼ五分。** Equal High/Low のブレイク 7,600件（XAUUSD＋EURUSD、2015〜2022年）で、+1ATR が −1ATR より先に来たのは **51.0%**（49.8〜52.1%）。ランダムな足は 49.2%。本人が「手放しで有効」とした 328件も 49.7%。→ [研究 10](studies/10-rp007-eq-break-follow-through/)
2. **損の大部分はコスト。** 最良の候補はスプレッドを払う前で1取引 **+0.023R**、スプレッドは約 **0.13R**。入り方の工夫で動いたのは ±0.03〜0.06R だけ。→ [研究 09](studies/09-eq-break-method/)
3. **水準の「質」もブレイク足の「質」も、続きを予測しない。** 反応回数・密集度・形成時間・足の大きさ・ヒゲ・抜け幅・形の点数のどれも、学習に使っていない年で予測しなかった（AUC 0.47〜0.50 前後）。足の大きさの見かけの効果は、SL の位置による計算上のものだった。→ [研究 01〜04](studies/)
4. **ブレイクが当てるのは「どれだけ動くか」で、「どちらに動くか」ではない。** ブレイク後の値幅はランダムな足より 0.80×ATR 大きく、予測できる（順位相関 +0.26）。方向は予測できない（+0.015）。→ [研究 06・07](studies/)
5. **本人の判断は再現できるが、儲からない。** 未見の事例で、水準 100%・ブレイク 89%・入り方 7件中5件が本人と一致した。そのうえで、成果とは関係がなかった。

| 候補（探索期間） | 取引 | 平均 Net R（95% 区間） |
|---|---|---|
| **EQ Break R6 / exec eq17**（1h の確定 → 1分足で入る）XAUUSD＋EURUSD | 893 | −0.109（−0.180〜−0.036） |
| 同じ・スプレッドを払う前 | 893 | +0.023 |
| 4h の確定 → 5分足で入る、XAUUSD だけ | 88 | +0.330（+0.049〜+0.629）。多くは 2025〜2026年の18取引から。20以上試した設定の1つで、仮説の扱い |

試した設定は各研究の `trials.csv` に約670行ある。これだけ試せば、偶然でも区間が 0 を上回るものは出る。だから確認期間と保留期間を残している。

## 現行の候補：EQ Break R6 / exec eq17

1. **1h の水準（rebound-v6）**：押し返された（12本以内に終値で大きく戻した）スイングの高値を、ほぼ同じ高さで2つ以上束ね、その一番上を線にする。→ [仕様](docs/algorithms/eq-rebound.md)
2. **確定ブレイク**：1h 足がその線を終値で抜けて確定する（窓で越えたもの、NY 12〜17時の確定は見送り）。
3. **エントリー（eq17）**：確定から30分以内に、1分足にも Equal High の検出を当て、1分足の Equal High を抜けた最初の足の終値で入る。→ [仕様](docs/algorithms/exec-1m-v2.md)
4. **決済**：SL は直前の1分足の谷の外。TP は RR 1.1 以上になる最初の 1h の水準（上限 3R）。+0.8R で建値、24時間で手仕舞い。売りは上下を反転。

実装：Python（`src/breakout/eqrebound.py`・`eqlevel.py`・`exec_ltf.py`）と TradingView のインジケーター（[`tools/tradingview/eq_break_r6_exec1m.pine`](tools/tradingview/eq_break_r6_exec1m.pine)）。インジケーターの処理は、652件すべてで Python と同じ取引になることを確かめた。

## 進め方

- **機械の検出を、本人の判断で確かめる。** 水準・ブレイク・入り方を判定ページやインジケーターで本人に見せ、その指摘で規則を直し、未見の事例で一致したら固定した（[`tools/expert-review/`](tools/expert-review/)）。
- **結果を見る前に手順を固定する。** 研究ごとに計画・仮説・通過基準をコミットしてから計算した。最初の研究は論文にした（[RP-001 の論文](studies/01-rp001-aoi-breakbar-sem/paper/paper.md)）。
- **期間を3つに分ける。** 探索期間は何度使ってもよく、試した設定はすべて記録する。確認期間（2023〜2024年）と保留期間（2026-05〜08）は、事前登録のあとに一度だけ開ける（[研究の進め方](docs/research-process.md)）。
- **比べる相手とコスト。** 条件をそろえたランダムな足や、ただの高値と比べ、現実的なスプレッド（XAUUSD 0.35ドル、EURUSD 0.8pips など）を入れる。
- **再現できること。** 共通のライブラリと検査・回帰テスト、研究ごとの `run_all.sh`、Python と照合した Pine Script・MQL5 への移植。

## リポジトリの構成

```
README.md, README.ja.md   この概要
docs/
  overview/summary.md     成果のまとめ（詳しい版）
  algorithms/             すべてのアルゴリズムの仕様（状態：現行／固定／履歴）
  research-process.md     研究の単位・期間の分割・事前登録の決まり
  decision-log.md         決めたことと、その理由・決定者
studies/                  研究ごとのフォルダ（始めた順）
  NN-名前/                README.md・plan.md・pipeline/（コードと run_all.sh）・results/・reports/
src/breakout/             共通のライブラリ（水準の検出・執行・成果・特徴量・期間）
tools/
  tradingview/            現行の TradingView インジケーター（前の版は archive/）
  mt5/                    MetaTrader 5 の EA（手法 v1.7）
  expert-review/          本人の判定ページ
tests/                    検査（pytest。回帰テストの指紋を含む）
data/                     価格データ（Dukascopy・OANDA・HistData。data/README.md）
```

研究の一覧と、それぞれの結論は [`studies/README.md`](studies/README.md)。

## 再現

```bash
pip install -r requirements.txt
python3 -m pytest                       # 検査と回帰テスト（約3分。速い検査だけなら -m "not slow"）
bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh          # RP-001（段階2には R と lavaan が必要）
bash studies/10-rp007-eq-break-follow-through/pipeline/run_all.sh   # RP-007
# 現行の候補 R6＋eq17 を探索期間に当てる（results/trials.csv に1行追記される）
python3 studies/09-eq-break-method/pipeline/run.py --tf 1m --det r6 --tp next \
    --set exec.struct=eq17 --set exec.rr_min=1.1 --set exec.tp_cap=3
python3 tools/tradingview/check_port_r6_exec1m.py   # インジケーターの処理と研究の実装の照合
```

## このあと

1. R6＋eq17 の設定を固定して事前登録し、確認期間（2023〜2024年）、次に保留期間に一度だけ当てる。
2. RP-001 と同じく、全体の否定の結果を論文にまとめる。
3. 続けるなら、パラメータではなく問いを変える（損切りを刈ったあとに戻ったら逆に取る、本人の判断を結果が出る前に記録する、など）。
