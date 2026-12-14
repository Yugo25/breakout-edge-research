# Testing my own trading edge: a pre-registered evaluation of a discretionary breakout method

Yugo · December 2026 · [日本語の概要 (README.ja.md)](../../README.ja.md)

## Abstract

After costs, my discretionary breakout method has no measurable edge. I tested it the way I would test someone else's claim, across 20 studies on XAUUSD, EURUSD and the S&P 500 from 2015 to 2026. Hypotheses were pre-registered, confirmation data was kept sealed, and every result was compared with matched random bars.

- After a confirmed 1-hour break, price reaches +1 ATR before −1 ATR in the break direction 51.0% of the time (95% CI 49.8–52.1%, 7,600 breaks).
- The most convincing exploratory bias, +2.5 percentage points, came out at −3.7 points (95% CI −7.9 to +0.7) in a single pre-registered test on sealed 2023–24 data.
- The strongest remaining signal earns +0.126R per trade before costs and −0.071R after them (612 trades).

A simple expectancy model explains the last result. If price moves without bias after entry, no choice of stop or target can recover a push that is smaller than the spread.

## 1. Introduction

The question was whether a method I trade on funded prop-firm accounts actually works, or only feels like it does. Discretionary traders rarely test their own rules. The rules live in judgment, the sample is small, and every losing trade can be explained away afterwards.

I turned the method into rules a computer can apply and tried hard to prove it wrong. The safeguards come from replication research rather than from trading practice: commit the test before seeing the data, keep data aside for one confirmation, count every attempt, and compare against a baseline that should show no effect.

The report makes three contributions:

1. **Judgment as measurement.** The level and break detectors were validated against my own blind ratings, and the consistency of those ratings was measured too.
2. **A pre-registered negative result.** The best exploratory finding failed its confirmation test, and the failure is reported in the same form as a success would have been.
3. **An explanation.** A one-line expectancy model shows why the remaining bias cannot be traded, whatever the exit rules.

## 2. The method under test

The method buys when a 1-hour candle closes above a level where price has been pushed back several times, and sells in the mirror case. The reasoning: each rebound means opposing orders entered at that price, so stop orders pool just beyond it. A break that sweeps those stops should run, pushed both by forced exits and by new orders in the break direction.

As traded and as coded, a long trade goes through four steps:

1. **Level.** On the 1-hour chart, find an *equal high*: at least two separate swings that were rejected at nearly the same price. Bars that merely touch or stall at a price do not count. Two detectors were built and frozen: **R6**, which catches larger, clearer levels, and **v1.7**, which also picks up finer ones.
2. **Break.** A 1-hour candle *closes* beyond the level; a wick through it is not a break.
3. **Entry.** Within 30 minutes of that close, drop to the 1-minute chart and enter when price closes above a 1-minute equal high.
4. **Exits.** The stop goes beyond the 1-minute structure that started the move. The target sits just before the next 1-hour level, with reward-to-risk of at least 1.1. No new trades are taken between 12:00 and 17:00 New York time.

In studies of the 1-hour break alone, the outcome is simpler: does price reach +1 ATR (average true range, a volatility yardstick) before −1 ATR in the break direction?

## 3. Data and research design

The design aims at one thing: no result should be able to look better than it is because of how it was found.

**Data.** The data are bid prices at 1-hour, 5-minute and 1-minute resolution for XAUUSD and EURUSD (Dukascopy) and the S&P 500 (HistData), 2015–2026, roughly 4 million one-minute bars per symbol. Costs are a fixed spread per symbol, for example $0.35 on gold and 0.8 pips on EURUSD. It is paid on entry and exit: longs buy at the ask and sell at the bid.

**Time splits.** Each event is tagged with the period its break bar falls in. Events whose outcome window crosses a boundary are dropped, so that no outcome leaks between periods.

| Period | Dates | Use |
| --- | --- | --- |
| Exploration | 2015–2022; Jan 2025–Apr 2026; Sep–mid-Nov 2026 | Any number of analyses |
| Confirmation | 2023–2024 | Opened once, after a pre-registered test is committed (XAUUSD Jan–Mar 2023 later released for rule-building) |
| Hold-out | May–Aug 2026 | Reserved; EURUSD May–Jul 2026 was later released for building detection rules |
| Forward | From 16 Nov 2026 | Prospective test of entry timing |

**Pre-registration.** Each study's plan, hypotheses and pass criteria were committed to git before its outcomes were computed. The reports cite those commits, and the full history is public, so the order of plan and result can be checked.

**Baselines.** Breaks were compared with non-break bars, or with random bars matched on year, hour of day, direction and risk size (within ±20%).

**Every attempt counted.** All 1,051 configurations tried during exploration are logged with their results, good or bad. A reader can judge how many shots were taken before any one result looked good.

## 4. Turning judgment into rules

The detectors reproduce my judgment well, and that judgment turned out to carry no information about the outcome. Before testing the method, I had to be sure the code tested *my* method and not a caricature of it.

I rated machine-detected cases on review pages that hid what happened afterwards. Each disagreement was traced to a rule, the rule was revised, and the final version was scored on cases I had not seen before.

| What was matched to my judgment | Rating rounds (judgments) | Agreement on unseen cases |
| --- | --- | --- |
| “Is this a level (AOI)?” | 5 (117) | 100% (50/50) |
| “Is this a break?” | 3 (110) | 89% (42/47); the earlier rule scored 70% |
| “Will this break follow through?”, as a yes/no rule | 6 (\~200) | 76%, Cohen’s κ 0.51: failed |
| The same question, as a continuous shape score | fitted on 140 | AUC 0.80 cross-validated; 1.00 on 30 unseen |

Two findings matter more than the agreement rates:

- **My own judgment is noisy at the margin.** Candles I had already rated were shown again without telling me. I gave the same follow-through answer in only 6 of 15 cases.
- **Reproducing my judgment does not reproduce an edge.** I rated 328 breaks as clearly valid, with no reservation. They reached +1 ATR first 49.7% of the time (binomial p = 0.96), and their net result at 1:1 was −0.049R (95% CI −0.155 to +0.056). The shape score did not predict follow-through either (slope +0.004, 95% CI −0.050 to +0.055, 1,571 breaks).

One observation points the other way. In 41 live trades, trades where my journal graded the level S or A won 15 of 28, and those graded B or C won 0 of 6 (p = 0.024). The sample is small and the grades were not blinded, so this is a hypothesis for the prospective test (Section 8), not a result.

## 5. Results

No version of the method has an edge after costs. The results build up in four steps, from the broadest question to the narrowest.

![Left: the RP-010 bias, +2.5 points in exploration, −3.7 points in the pre-registered confirmation. Right: RP-015, +0.126R before the spread, −0.071R after.](../figures/headline.png)

*Figure 1. Left: the bias that looked best in exploration reversed in its single pre-registered test (Section 5.3). Right: the strongest remaining signal is positive before costs and negative after them (Section 5.4). Dots are estimates; lines are 95% intervals (97.5% for the exploration estimate, as pre-specified).*

**5.1 Direction after a break is a coin flip.** Across 7,600 1-hour equal-level breaks, price reached +1 ATR before −1 ATR in the break direction 51.0% of the time (95% CI 49.8–52.1%).

**5.2 Quality does not predict the outcome.** RP-001 used gold, 2015 onward, and committed its procedure before any outcome was computed.

- The 1,735 breaks could not be told apart from matched random bars. The +1R hit rate differed by +2.1 points (95% CI −0.8 to +4.8), and the expected value at a 1R target was −0.087R after costs.
- A pre-registered structural equation model (R, lavaan) failed its measurement criteria. The level indicators did not form one “strength” factor (reaction count and tightness correlate at r = −0.578).
- Level and candle features predicted held-out years at AUC 0.47–0.50, which is chance.
- Apparent effects of candle size and wick shape were arithmetic. The stop sits at the bar’s far end, so bar shape changes the stop distance, not the direction.

**5.3 The best exploratory bias failed its pre-registered test.** RP-010 asked whether R6 breaks move in the break direction more often than non-break bars. Exploration passed the plan’s criteria. The definition was then frozen, the confirmation test was committed, and it was run once on the sealed data.

| RP-010, +1 ATR before −1 ATR | After a break | Non-break bars | Difference |
| --- | --- | --- | --- |
| Exploration | 52.5% (3,189) | 50.0% | +2.5 pt (97.5% CI +0.4 to +4.5) |
| Confirmation 2023–24, pre-registered | 46.4% (580) | 50.0% | −3.7 pt (95% CI −7.9 to +0.7) |

No threshold (±0.5 to 2 ATR), symbol or feature subgroup shows a bias in the confirmation data. The exploration difference was most likely an artefact of searching many cuts, or of that period.

**5.4 What is left is real but smaller than the spread.** A small bias does exist in the exploration data. It sits in the first 15 minutes or so after the close, and it is largest for strong candles that overshoot the level only slightly relative to its size: +7.6 points (RP-014). Traded at the first 1-minute open after the close, with stop and target at ±0.7 ATR (RP-015, 612 trades):

| RP-015 | Mean R per trade (95% CI) |
| --- | --- |
| Before the spread | +0.126 (+0.047 to +0.199) |
| After the spread | −0.071 (−0.144 to +0.001) |

The spread cost averaged 0.198R, about 1.35 times its nominal share of the risk. With tight stops, small moves around the entry make you pay more than the quoted spread. My live entry rule, a 1-minute equal-high break within 30 minutes, does not capture the bias either: R6 + eq17 returned −0.109R (95% CI −0.180 to −0.036) over 893 trades, against +0.023R before costs.

Two side results: price does *not* reverse after sweeping a level (RP-012), but the *size* of the move after a break is predictable from context (RP-005), even though its direction is not.

## 6. Why it fails: a one-line expectancy model

The expected result of a trade depends only on the push left at entry and the cost, not on where the stop and target go. Let δ be the push still left in price at entry, in ATR: the part of the breakout that has not yet shown up. Assume that after this push, price moves without directional bias. Then the probability of reaching +k before −k follows from the gambler’s ruin problem:

$$
P(+k \text{ before } -k) = \frac{1}{2} + \frac{\delta}{2k}
$$

For a stop at distance s, a target at r × s and a round-trip cost c, the expected result in units of risk is:

$$
E[R] = \frac{\delta - c}{s}
$$

Three consequences follow:

- **Exits cannot create an edge.** The reward-to-risk ratio r and breakeven rules drop out of the formula. A tighter stop scales up δ and c by the same factor, so it helps only if δ > c already.
- **The data put δ below c.** Hit rates from the exploration data imply δ of 0.04–0.05 ATR. Costs run 0.03–0.13 ATR, depending on symbol and period. RP-015’s +0.126R before costs is close to the model’s +0.15R (δ 0.106 ATR ÷ 0.7 ATR stop) for the strongest subgroup.
- **Waiting costs δ.** If the push decays after the close, a 1-minute trigger that waits for confirmation enters after most of δ has gone. That is what the 1-minute execution results show.

The model turns the open question into a single one: which observable features make δ larger than c? So far, none has done so out of sample.

## 7. Limitations

The negative result applies to the method as defined in code. It does not prove that every discretionary use of the idea fails.

- **Rules are not the whole of discretion.** Live, I also weigh higher-timeframe trend, news and how a market is behaving that day. The rules leave those out, and my own ratings vary at the margin (6 of 15 repeats agreed).
- **Costs are simplified.** A fixed spread per symbol is charged on bid data. Real spreads widen at certain hours and around news, so true costs are probably higher than modelled.
- **Few confirmations.** Exploration tried 1,051 configurations; the sealed 2023–24 data has been spent once (RP-010). Further confirmations will need new symbols or new months.
- **Some reserved data was released.** XAUUSD Jan–Mar 2023 and EURUSD May–Jul 2026 were later used to build rules, so they no longer count as unseen for those symbols.
- **Market regime.** Gold rose steeply in 2025–26. An exploratory 4-hour + 5-minute variant on XAUUSD reached +0.33R over 88 trades, mostly in that period, and is not confirmed.
- **Implementation.** Most of the code was written by an AI assistant to my specifications (see Appendix). Unit tests, look-ahead checks and regression fingerprints guard the code, but they cannot catch a misreading that the specification and the code share.

## 8. Conclusion and what changed

A method that felt right failed every test that could have shown an edge, and I now know why: the push it relies on is real, but smaller than what it costs to trade.

The project changed how I work in three ways:

1. **From proving to prospectively testing.** I no longer search for a mechanical edge in old data. Live breaks are logged before the outcome is known, under a fixed discussion protocol, so that my discretionary judgment can be tested going forward. The forward period from 16 November 2026 is already reserved for a pre-registered test of my entry-timing rule (RP-006).
2. **Cost first.** The model says the only lever is δ against c. The questions I ask of a setup are now how much push is left at entry and how large the spread is relative to the stop, not where to put the target.
3. **Judgment needs measuring too.** My ratings were reproducible by code yet uninformative about outcomes, and inconsistent at the margin. That is the main reason I want a written record of each live decision before the result is known.

The broader lesson goes beyond trading. A pre-registered test, sealed data and a log of every attempt made it impossible to keep believing a result that only looked good in exploration.

## Appendix: reproducibility, my role and the use of AI

**Code and data.** Everything is in the repository [Yugo25/breakout-edge-research](https://github.com/Yugo25/breakout-edge-research), with full commit history from October to December 2026. Price data are not redistributed because of the providers’ terms. A script downloads and converts them, and checksums identify the exact files used. Tests that need price data are skipped without it; continuous integration runs the rest plus a type check on every push.

| Where | What |
| --- | --- |
| [README](../../README.md) | Overview, headline figure, how to reproduce |
| [studies/13-rp010-1h-break-bias](../../studies/13-rp010-1h-break-bias) | The pre-registered confirmation test (Section 5.3) |
| [studies/18-rp015-close-entry-trades](../../studies/18-rp015-close-entry-trades) | The cost result (Section 5.4) |
| [studies/01-rp001-aoi-breakbar-sem](../../studies/01-rp001-aoi-breakbar-sem) | RP-001 and its paper (Japanese) |
| [docs/method/theory-model.md](../../docs/method/theory-model.md) | The expectancy model (Section 6, Japanese) |
| [docs/decision-log.md](../../docs/decision-log.md) | Every decision, its reason and who made it |

**My role and the use of AI.** I designed the research questions, the trading rules under test, the pass criteria and the data splits. I made every rating used to validate the detectors and every go/no-go decision. Most of the code, analyses and report drafts were produced by Claude (Anthropic) working as a research assistant under written rules, and I reviewed and directed each step. The commit history shows this split openly.
