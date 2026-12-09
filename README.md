# 1h Break Strategy — does a discretionary breakout method have a statistical edge?

[日本語版 README](README.ja.md)

This repository tests whether a discretionary trading method — **entering after a 1-hour candle closes through a price level where orders have accumulated** — has an edge that survives transaction costs. The trader's tacit judgments were turned into mechanical rules, validated against the trader's own blind ratings, and then evaluated on 2015–2026 data with pre-specified procedures and untouched hold-out years.

**Status (2026-11-25): exploration phase concluded.** No version of the method showed an edge after costs in the exploration data. The most promising candidate, **EQ Break R6 / exec eq17**, is the one to freeze for a single pre-registered test on the confirmation years (2023–2024), which have never been used.

## Key findings

All numbers come from the exploration periods (2015–2022, 2025-01 to 2026-04, 2026-09 to 2026-11) with 95% confidence intervals (day-level bootstrap); spreads are included unless stated.

1. **After a confirmed 1h level break, direction is close to a coin flip.** Across 7,600 Equal-High/Low breaks (XAUUSD + EURUSD, 2015–2022), price reached +1 ATR before −1 ATR in **51.0%** of cases (49.8–52.1%), versus 49.2% for random bars. Breaks the trader rated "clearly valid" did no better (49.7%, 328 cases). → [study 10](studies/10-rp007-eq-break-follow-through/)
2. **Costs explain most of the loss.** Before spread, the best candidate averages **+0.023R** per trade; the spread costs about **0.13R**. Execution refinements moved results by only ±0.03–0.06R. → [study 09](studies/09-eq-break-method/)
3. **Neither level "quality" nor breakout-candle "quality" predicts follow-through.** Touch counts, clustering, formation time, candle size, wicks, break depth and a learned "shape score" all failed out of sample (AUC ≈ 0.47–0.50). The apparent effect of candle size was an artifact of stop placement. → [studies 01–04](studies/)
4. **Breaks predict *how much* price moves, not *which way*.** The post-break range is 0.80 ATR larger than after random bars and is predictable (rank correlation +0.26); direction is not (+0.015). → [studies 06–07](studies/)
5. **An apparent bias after R6 breaks did not survive pre-registered confirmation.** In the exploration years, price reached +1 ATR before −1 ATR in 52.5% of 3,189 R6 breaks versus 50.0% after non-break bars (+2.5pt). Tested once on the untouched 2023–24 data with a pre-registered protocol, it was 46.4% of 580 breaks (−3.7pt, 95% CI −7.9 to +0.7): not replicated. Pooled: +1.5pt (−0.1 to +3.3), smaller than the spread. This was the first use of the confirmation years. → [study 13](studies/13-rp010-1h-break-bias/)
6. **The 1h break adds little to the 1-minute entry.** The same 1-min execution applied after every 1h close *without* a break (113,183 trades) averages −0.159R, versus −0.130R right after a break (1,233 trades): a difference of +0.029R (−0.033 to +0.095). Matching the control on candle strength halves it. → [study 12](studies/12-rp009-htf-break-bias/)
7. **The trader's judgment is reproducible, but not profitable.** Mechanical rules matched the trader on unseen cases (levels 100%, breaks 89%, entries 5 of 7), yet the matched rules carried no edge.

| Candidate (exploration data) | Trades | Mean net R (95% CI) |
|---|---|---|
| **EQ Break R6 / exec eq17** (1h break → 1-min entry), XAUUSD + EURUSD | 893 | −0.109 (−0.180 to −0.036) |
| same, before spread | 893 | +0.023 |
| same, stop at the lowest point since the first 1-min reaction (indicator default since 2026-11-25) | 890 | −0.072 (−0.148 to +0.004) |
| 4h break → 5-min entry, XAUUSD only | 88 | +0.330 (+0.049 to +0.629): mostly 18 trades in 2025–26; one of 20+ configurations, treated as a hypothesis only |

About 670 configurations are logged in the studies' `trials.csv` files. With that many attempts a few positive intervals are expected by chance, which is why the confirmation and hold-out years were reserved for pre-registered tests. The confirmation years (2023–24) have now been used once, for the RP-010 bias test (not replicated); the hold-out months remain untouched.

## The current candidate: EQ Break R6 / exec eq17

1. **1h level (rebound-v6):** find swing highs that were rejected (price closed well back below them within 12 bars), group two or more at nearly the same price, and take the top of the group. → [spec](docs/algorithms/eq-rebound.md)
2. **Confirmed break:** a 1h candle closes above that level (skipped if it gapped through, or if it closes between 12:00 and 17:00 New York time).
3. **Entry (eq17):** within 30 minutes of the 1h close, apply the Equal-High detector to 1-minute bars and buy at the close of the first 1-minute candle that breaks a 1-minute Equal High. → [spec](docs/algorithms/exec-1m-v2.md)
4. **Exits:** stop below the latest 1-minute swing low; target at the first 1h level giving RR ≥ 1.1 (capped at 3R); move the stop to breakeven at +0.8R; close after 24 hours. Shorts mirror longs.

Implementations: Python (`src/breakout/eqrebound.py`, `eqlevel.py`, `exec_ltf.py`) and a TradingView indicator ([`tools/tradingview/eq_break_r6_exec1m.pine`](tools/tradingview/eq_break_r6_exec1m.pine)) whose processing matches the Python results trade-for-trade on all 652 test events.

## How the research was run

- **Mechanical detection validated against the trader.** Levels, breaks and entries were shown to the trader in blind rating pages and indicator overlays; rules were revised from the feedback and frozen once they matched unseen cases. → [`tools/expert-review/`](tools/expert-review/)
- **Pre-specified procedures.** Each study's plan, hypotheses and pass/fail criteria were committed before results were computed; the first study is written up as a paper. → [RP-001 paper](studies/01-rp001-aoi-breakbar-sem/paper/paper.md)
- **Three-way time split.** Exploration data can be reused freely (every attempt is logged); confirmation (2023–2024) and hold-out (2026-05 to 2026-08) data are opened only once, after pre-registration. → [research process](docs/research-process.md)
- **Baselines and costs.** Results are compared with matched random bars and plain swing highs, with realistic spreads (e.g. XAUUSD $0.35, EURUSD 0.8 pips).
- **Reproducibility.** Shared library code with unit and regression tests, per-study `run_all.sh` scripts, and ports to Pine Script and MQL5 checked against Python.

## Repository layout

```
README.md, README.ja.md   this overview
docs/
  overview/summary.md     full summary of the results (Japanese)
  algorithms/             specification of every algorithm, with status (current / frozen / history)
  research-process.md     how studies, time splits and pre-registration work
  decision-log.md         every decision, its reason, and who made it
studies/                  one folder per study, in chronological order
  NN-name/                README.md, plan.md, pipeline/ (code, run_all.sh), results/, reports/
src/breakout/             shared library (level detection, execution, outcomes, features, time splits)
tools/
  tradingview/            current TradingView indicator (earlier versions in archive/)
  mt5/                    MetaTrader 5 expert advisor (method v1.7)
  expert-review/          blind rating pages used to validate detectors against the trader
tests/                    pytest suite (unit tests and regression fingerprints)
data/                     price data (Dukascopy, OANDA via TradingView, HistData); see data/README.md
```

| # | Study | Question | Outcome |
|---|---|---|---|
| 00 | [Early exploration](studies/00-early-exploration/) | Can level quality predict breakout success? | No (CV AUC 0.495) |
| 01 | [RP-001 Level and candle](studies/01-rp001-aoi-breakbar-sem/) | Do level and candle features predict +1R or extension? | No; 1,735 breaks ≈ random bars (paper) |
| 02 | [RP-002 Candle shape](studies/02-rp002-breakbar-shape/) | Do wicks and spinning tops matter? | No |
| 03 | [RP-003 Break depth](studies/03-rp003-break-confirmation/) | Does requiring a deeper break help? | No |
| 04 | [RP-004 Continuation shape](studies/04-rp004-break-quality/) | Does the trader's "strong break" shape predict extension? | Reproduced the trader (AUC 0.80), no prediction |
| 05 | [Trade journal](studies/05-trade-journal/) | Do the trader's 41 trades support two hypotheses? | Same direction, not distinguishable from chance |
| 06 | [Level detector v8](studies/06-aoi-v8-detection/) | Trader-like levels with 5-min execution | No edge; the loss is the cost |
| 07 | [RP-005 Trajectories](studies/07-rp005-post-break-trajectory/) | Latent growth model of post-break paths | Magnitude predictable, direction not |
| 08 | [RP-006 Entry timing](studies/08-rp006-entry-timing/) | Is entering early better? | Not distinguishable; forward test registered |
| 09 | [**EQ break method**](studies/09-eq-break-method/) | The trader's full method as rules, with 1-min execution | **Current candidate R6 + eq17: −0.109R** |
| 10 | [RP-007 Follow-through](studies/10-rp007-eq-break-follow-through/) | Which conditions give follow-through? | None (51.0% overall) |
| 12 | [RP-009 Does the 1h break bias 1-min execution?](studies/12-rp009-htf-break-bias/) | Same 1-min entries after a 1h break vs. after any other 1h close | Not distinguishable (+0.029R, −0.033 to +0.095) |
| 14 | [RP-011 Bias in the first two hours](studies/14-rp011-short-horizon-bias/) | Is there a bias at the 1-minute scale (±0.7 ATR) within 2 hours of the break? | Exploration only: +3.0pt (+1.1 to +4.9), concentrated in the first ~15 min; gone when starting 30 min later. Not yet confirmed |
| 15 | [RP-012 Reversal after stop sweeps](studies/15-rp012-sweep-reversal/) | After price trades through an EQ level and closes back inside, does it reverse? | No: 49.8% (2,140; −0.2pt vs all bars, −0.4pt vs ordinary 20-bar highs/lows). 46% of R6 breaks close back inside within 3 bars, yet the move after is a coin flip |
| 13 | [RP-010 1h-level bias after an EQ break](studies/13-rp010-1h-break-bias/) | Does price move in the break direction more often than after non-break bars? | Exploration: 52.5% vs 50.0% (+2.5pt). **Pre-registered confirmation (2023–24): not replicated, 46.4% (−3.7pt, −7.9 to +0.7)** |

## Reproduce

```bash
pip install -r requirements.txt
python3 -m pytest                       # tests and regression fingerprints (~3 min; fast subset: -m "not slow")
bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh          # RP-001 (stage 2 needs R + lavaan)
bash studies/10-rp007-eq-break-follow-through/pipeline/run_all.sh   # RP-007
# current candidate R6 + eq17 on the exploration data (appends a row to results/trials.csv)
python3 studies/09-eq-break-method/pipeline/run.py --tf 1m --det r6 --tp next \
    --set exec.struct=eq17 --set exec.rr_min=1.1 --set exec.tp_cap=3
python3 tools/tradingview/check_port_r6_exec1m.py   # indicator logic vs. research implementation
```

## Next steps

1. Pre-register the frozen R6 + eq17 configuration and evaluate it once on the confirmation years (2023–2024), then on the hold-out period.
2. Write up the overall negative result, as was done for RP-001.
3. If research continues, change the question rather than the parameters (for example, fading failed breaks after a stop sweep, or recording the trader's own decisions before outcomes are known).

Documentation other than this README is in Japanese.
