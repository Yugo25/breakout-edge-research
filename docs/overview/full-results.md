# Full results overview (detailed, as of 2026-12-09)

This is the detailed research overview that served as the README until the public release. The shorter [README](../../README.md) is the entry point.

This repository tests whether a discretionary trading method — **entering after a 1-hour candle closes through a price level where orders have accumulated** — has an edge that survives transaction costs. The trader's tacit judgments were turned into mechanical rules, validated against the trader's own blind ratings, and then evaluated on 2015–2026 data with pre-specified procedures and reserved confirmation years.

**Status (2026-12-09).** No mechanically defined version of the method has shown an edge after costs, including a pre-registered test on the confirmation years. A small directional bias does appear in the first ~15 minutes after the break, and it is larger for strong break candles that overshoot the level only slightly relative to the level's size — but in the exploration data it is smaller than the spread. The research results are now condensed into a [discretionary trading manual](../../docs/method/discretionary-manual.md) that keeps only the factors with supporting evidence, to be tested by forward recording, and a [theory model](../../docs/method/theory-model.md) that explains why exits cannot rescue a bias smaller than the cost.

## Key findings

Unless stated otherwise, numbers come from the exploration periods (2015–2022, 2025-01 to 2026-04, 2026-09 to 2026-11) with 95% confidence intervals (day- or week-block bootstrap); spreads are included.

**Established (held out of sample or in the confirmation years)**

1. **After a confirmed 1h level break, direction is close to a coin flip.** Across 7,600 Equal-High/Low breaks (XAUUSD + EURUSD, 2015–2022), price reached +1 ATR before −1 ATR in **51.0%** of cases (49.8–52.1%), versus 49.2% for random bars. Breaks the trader rated "clearly valid" did no better (49.7%, 328 cases). → [study 10](../../studies/10-rp007-eq-break-follow-through/)
2. **An apparent bias after R6 breaks did not survive pre-registered confirmation.** Exploration: 52.5% of 3,189 breaks vs 50.0% after non-break bars (+2.5pt). Tested once on the untouched 2023–24 data: 46.4% of 580 breaks (−3.7pt, −7.9 to +0.7). Levels with a deep pullback between the two swings, the one "clean level" definition that passed in exploration (54.6% vs 50.2%), also fell to 46.2% vs 46.5%. → [study 13](../../studies/13-rp010-1h-break-bias/), [study 11](../../studies/11-rp008-clean-eq/)
3. **Neither level "quality" nor breakout-candle "quality" predicts direction.** Touch counts, formation time, candle size, wicks, break depth, a learned shape score and reaction volume all failed (AUC ≈ 0.47–0.50; volume −0.6pt). → [studies 01–04](../../studies/), [study 19](../../studies/19-rp016-reaction-band/)
4. **Costs explain most of the loss.** Before spread, every method is near zero (best candidate +0.023R); the spread costs about 0.13R per 1-minute trade, and close stops pay about 1.35× the nominal spread. → [study 09](../../studies/09-eq-break-method/), [study 18](../../studies/18-rp015-close-entry-trades/)
5. **No reversal after stop sweeps either.** After price trades through an EQ level and closes back inside, the opposite move comes first 49.8% of the time (2,140 cases). → [study 15](../../studies/15-rp012-sweep-reversal/)
6. **Breaks predict how much price moves, not which way** (rank correlation +0.26 for range, +0.015 for direction), and **the trader's judgment is reproducible but not profitable** (levels 100%, breaks 89% agreement on unseen cases). → [studies 06–07](../../studies/)

**Promising, exploration only (not confirmed)**

7. **The bias is concentrated in the first ~15 minutes.** Within 2 hours of the break, ±0.7 ATR: +3.0pt (+1.1 to +4.9); starting 30 minutes later: +0.6pt. → [study 14](../../studies/14-rp011-short-horizon-bias/)
8. **Strong candles with a shallow overshoot relative to the level's size show the largest bias**: 57.6% (+7.6pt, +3.1 to +11.8; 521 breaks). Measured in ATR without scaling by the level, the effect disappears. → [studies 16–17](../../studies/17-rp014-relative-overshoot/)
9. **Entering at the close on that group is positive before costs (+0.126R, +0.047 to +0.199) but not after (−0.071R, −0.144 to +0.001; 612 trades).** → [study 18](../../studies/18-rp015-close-entry-trades/)

| Candidate (exploration data) | Trades | Mean net R (95% CI) |
|---|---|---|
| **EQ Break R6 / exec eq17** (1h break → 1-min entry), XAUUSD + EURUSD | 893 | −0.109 (−0.180 to −0.036) |
| same, stop at the lowest point since the first 1-min reaction (indicator default since 2026-11-25) | 890 | −0.072 (−0.148 to +0.004) |
| strong shallow-overshoot breaks, enter at the close, stop beyond the break candle | 612 | +0.014 (−0.038 to +0.070) |
| strong shallow-overshoot breaks, original v1.7 1-min trigger | 296 | −0.032 (−0.169 to +0.111) |
| 4h break → 5-min entry, XAUUSD only | 88 | +0.330 (+0.049 to +0.629): mostly 18 trades in 2025–26; hypothesis only |

About 1,050 configurations are logged in the studies' `trials.csv` files. With that many attempts a few positive intervals are expected by chance, which is why confirmation data are opened only once after pre-registration. The confirmation years (2023–24) have been used once (study 13); new symbols (USDJPY, NAS100, GBPUSD, Nikkei 2015–2024) are sealed for a single confirmation; the hold-out months remain untouched.

## The theory in one line

Treat the unexecuted push left at the close of the break candle as δ (in ATR). If price afterwards moves without bias, then P(+k before −k) = ½ + δ/2k and **E[R] = (δ(t_e) − c) / s**: stop, target, R:R and breakeven rules drop out, and the trade is positive only if the remaining push at entry exceeds the cost. Estimated δ is about 0.04 ATR overall and 0.106 ATR in the best group; costs range from 0.028 (XAUUSD 2025–26) to 0.126 ATR (XAUUSD 2015–22). → [theory model](../../docs/method/theory-model.md)

## Using the method (discretionary manual)

The [manual](../../docs/method/discretionary-manual.md) (Japanese) turns the results into a checklist for live trading:

1. **Prepare before the session:** compute the cost ratio c = spread ÷ 1h ATR (skip above 0.05); draw only levels that meet the EQ definition, in advance.
2. **Identify the 1h EQ:** two or more swings rejected at the same price, and measure the pullback depth D between them.
3. **Judge the break candle at the close:** body close through the level, no gap; strong candle (body ≥ 0.94 ATR and body/range ≥ 0.5) and shallow overshoot rel = (high − level) ÷ D ≤ 0.3.
4. **Score within one minute** (11 points; the strong-shallow break type is required).
5. **Enter on a 1-minute EQ break within 30 minutes** (ideally 15), with R:R ≥ 1.1 and spread ÷ stop ≤ 0.10.
6. **Record every decision before the outcome**, including skips (codes N1–N12), to test the discretionary edge prospectively.

Live breaks are discussed with Claude as a thinking partner under a fixed [discussion protocol](../../docs/method/discussion-protocol.md) (Japanese): the trader writes their own read and probability first, Claude measures the break with the research definitions ([`tools/partner/measure.py`](../../tools/partner/measure.py)) and returns the rule verdict, the strongest counter-argument and one question, and both reads are logged before the outcome so that calibration and disagreements can be scored.

## How the research was run

- **Mechanical detection validated against the trader.** Levels, breaks and entries were shown to the trader in blind rating pages and indicator overlays; rules were revised from the feedback and frozen once they matched unseen cases. → [`tools/expert-review/`](../../tools/expert-review/)
- **Pre-specified procedures.** Each study's plan, hypotheses and pass/fail criteria were committed before results were computed; the first study is written up as a paper. → [RP-001 paper](../../studies/01-rp001-aoi-breakbar-sem/paper/paper.md)
- **Time splits.** Exploration data can be reused freely (every attempt is logged); confirmation (2023–2024), hold-out (2026-05 to 2026-08) and forward (from 2026-11-16) data are opened only once, after pre-registration. → [research process](../../docs/research-process.md)
- **Baselines and costs.** Results are compared with all non-break bars, strength-matched bars and plain swing highs, with realistic spreads (e.g. XAUUSD $0.35, EURUSD 0.8 pips).
- **Reproducibility.** Shared library code with unit and regression tests, per-study `run_all.sh` scripts, and ports to Pine Script and MQL5 checked against Python.

## Repository layout

```
README.md, README.ja.md   this overview
docs/
  method/                 discretionary manual and theory model (start here to use the method)
  overview/summary.md     full summary of the results (Japanese)
  algorithms/             specification of every algorithm, with status (current / frozen / history)
  research-process.md     how studies, time splits and pre-registration work
  decision-log.md         every decision, its reason, and who made it
studies/                  one folder per study, in chronological order (index: studies/README.md)
  NN-name/                README.md, plan.md, pipeline/ (code, run_all.sh), results/, reports/
src/breakout/             shared library (level detection, execution, outcomes, features, time splits)
tools/
  tradingview/            current TradingView indicators (earlier versions in archive/)
  mt5/                    MetaTrader 5 expert advisor (method v1.7)
  partner/                measurement for live discussions (manual's numbers, gates and score for one break)
  expert-review/          blind rating pages used to validate detectors against the trader
tests/                    pytest suite (unit tests and regression fingerprints)
data/                     price data (Dukascopy, OANDA via TradingView, HistData); see data/README.md
```

| # | Study | Question | Outcome |
|---|---|---|---|
| 00 | [Early exploration](../../studies/00-early-exploration/) | Can level quality predict breakout success? | No (CV AUC 0.495) |
| 01 | [RP-001 Level and candle](../../studies/01-rp001-aoi-breakbar-sem/) | Do level and candle features predict +1R or extension? | No; 1,735 breaks ≈ random bars (paper) |
| 02 | [RP-002 Candle shape](../../studies/02-rp002-breakbar-shape/) | Do wicks and spinning tops matter? | No |
| 03 | [RP-003 Break depth](../../studies/03-rp003-break-confirmation/) | Does requiring a deeper break help? | No |
| 04 | [RP-004 Continuation shape](../../studies/04-rp004-break-quality/) | Does the trader's "strong break" shape predict extension? | Reproduced the trader (AUC 0.80), no prediction |
| 05 | [Trade journal](../../studies/05-trade-journal/) | Do the trader's 41 trades support two hypotheses? | Same direction, not distinguishable from chance |
| 06 | [Level detector v8](../../studies/06-aoi-v8-detection/) | Trader-like levels with 5-min execution | No edge; the loss is the cost |
| 07 | [RP-005 Trajectories](../../studies/07-rp005-post-break-trajectory/) | Latent growth model of post-break paths | Magnitude predictable, direction not |
| 08 | [RP-006 Entry timing](../../studies/08-rp006-entry-timing/) | Is entering early better? | Not distinguishable; forward test registered |
| 09 | [**EQ break method**](../../studies/09-eq-break-method/) | The trader's full method as rules, with 1-min execution | Candidate R6 + eq17: −0.109R |
| 10 | [RP-007 Follow-through](../../studies/10-rp007-eq-break-follow-through/) | Which conditions give follow-through? | None (51.0% overall) |
| 11 | [RP-008 Clean levels](../../studies/11-rp008-clean-eq/) (record only) | Do "cleaner" levels follow through more? | Deep pullback ≥ 2.5 ATR passed in exploration (54.6% vs 50.2%); not replicated in confirmation (46.2%) |
| 12 | [RP-009 1h bias on 1-min execution](../../studies/12-rp009-htf-break-bias/) | Same 1-min entries after a 1h break vs. after any other 1h close | Not distinguishable (+0.029R, −0.033 to +0.095) |
| 13 | [RP-010 1h-level bias](../../studies/13-rp010-1h-break-bias/) | Does price move in the break direction more often than after non-break bars? | Exploration +2.5pt; **pre-registered confirmation: not replicated (−3.7pt)** |
| 14 | [RP-011 First two hours](../../studies/14-rp011-short-horizon-bias/) | Bias at the 1-min scale (±0.7 ATR) within 2 hours? | +3.0pt, concentrated in the first ~15 min (exploration) |
| 15 | [RP-012 Sweep reversal](../../studies/15-rp012-sweep-reversal/) | After a close back inside the level, does price reverse? | No (49.8%) |
| 16 | [RP-013 Remaining fuel](../../studies/16-rp013-remaining-fuel/) | Do breaks that barely overshoot the level show more bias? | Not distinguishable (+0.8pt) |
| 17 | [RP-014 Relative overshoot](../../studies/17-rp014-relative-overshoot/) | Strong candles: overshoot scaled by the level's size | Shallow third +7.6pt vs non-break bars; primary contrast +5.2pt (CI includes 0) |
| 18 | [RP-015 Close-entry trades](../../studies/18-rp015-close-entry-trades/) | Does entering at the close on that group survive the spread? | No: +0.126R before, −0.071R after spread |
| 19 | [RP-016 Reaction volume](../../studies/19-rp016-reaction-band/) | Do levels with more volume at the reactions show more bias? | Not distinguishable (−0.6pt) |

## Reproduce

```bash
pip install -r requirements.txt
python3 -m pytest                       # tests and regression fingerprints (~4 min; fast subset: -m "not slow")
bash studies/01-rp001-aoi-breakbar-sem/pipeline/run_all.sh          # RP-001 (stage 2 needs R + lavaan)
bash studies/17-rp014-relative-overshoot/pipeline/run_all.sh        # RP-014 (each study has its own run_all.sh)
# candidate R6 + eq17 on the exploration data (appends a row to results/trials.csv)
python3 studies/09-eq-break-method/pipeline/run.py --tf 1m --det r6 --tp next \
    --set exec.struct=eq17 --set exec.rr_min=1.1 --set exec.tp_cap=3
python3 tools/tradingview/check_port_r6_exec1m.py   # indicator logic vs. research implementation
```

## Next steps

1. Fix one entry rule for the strong shallow-overshoot group, pre-register it, and test it once on two sealed symbols (USDJPY, NAS100, 2015–2024).
2. Apply the same definition to 4h breaks, where the spread is a smaller share of the move.
3. Record the trader's own decisions with the [manual](../../docs/method/discretionary-manual.md) before outcomes are known (forward test).
4. Write up the overall negative result and the theory, as was done for RP-001.

Documentation other than this README is in Japanese.
