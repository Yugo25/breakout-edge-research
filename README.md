# Does my trading strategy actually work? A pre-registered test of a discretionary breakout method

[![tests](https://github.com/Yugo25/breakout-edge-research/actions/workflows/tests.yml/badge.svg)](https://github.com/Yugo25/breakout-edge-research/actions/workflows/tests.yml)

**[Technical report (PDF, 8 pages)](docs/report/technical-report.pdf)** · [Markdown version](docs/report/technical-report.md) · [日本語版 README](README.ja.md) · [Detailed results](docs/overview/full-results.md) · [RP-001 paper (Japanese)](studies/01-rp001-aoi-breakbar-sem/paper/paper.md)

I trade a discretionary method on funded prop-firm accounts: **enter after a 1-hour candle closes through a price level where orders have built up** (an "equal high/low"). It felt like it worked. This repository is the record of turning that feeling into testable rules and trying hard to prove it wrong, using the same safeguards as a replication study.

**Result: after costs, no mechanically defined version of the method has an edge.** The one bias that looked convincing in exploration disappeared in a pre-registered test on data held back for that purpose, and the strongest remaining signal is smaller than the bid-ask spread.

![Headline results](docs/figures/headline.png)

## Start here

For the full argument in one place, read the [technical report](docs/report/technical-report.pdf). If you have five minutes, read these three things:

1. [Study 13 (RP-010)](studies/13-rp010-1h-break-bias/): the pre-registered confirmation test. The plan and the sealed-data protocol were committed before the result, and you can check the order in the history.
2. [`src/breakout/splits.py`](src/breakout/splits.py) and [`src/breakout/outcomes.py`](src/breakout/outcomes.py): how the data are kept apart and how a trade is scored, bid/ask spread included. Both are short, typed and commented in English.
3. [`tests/`](tests/): unit tests plus regression fingerprints that pin frozen algorithm versions; CI runs them on every push.

## At a glance

| | |
|---|---|
| **Question** | Does price move in the break direction often enough, after a confirmed 1h level break, to pay for trading costs? |
| **Data** | XAUUSD, EURUSD, S&P 500; 1h, 5m and 1m bars, 2015–2026 (≈ 4M one-minute bars per symbol) |
| **Design** | Exploration / confirmation / hold-out time splits; hypotheses and pass criteria committed to git before results are computed; matched random-bar baselines; realistic spreads |
| **Scale** | 20 studies, 1,051 logged configurations, ~220 logged decisions, ~23k lines of Python, ~140 tests |
| **Outcome** | Direction after a break is close to a coin flip (51.0%, 95% CI 49.8–52.1%, 7,600 breaks); losses are mostly the spread |

## What I did

**1. Turned tacit judgment into rules, and measured whether the rules matched me.**
I rated machine-detected levels and breaks on blind rating pages (outcomes hidden), and the detectors were revised until they matched my judgments on cases they had not seen: levels 100% (50/50), breaks 89% (42/47). This is a judgment-elicitation problem as much as a coding one. The work also measured my own consistency: shown the same candles again without being told, I gave the same "strong break" answer in only 6 of 15 cases. → [study 01](studies/01-rp001-aoi-breakbar-sem/), [study 03](studies/03-rp003-break-confirmation/), [study 04](studies/04-rp004-break-quality/), [rating tools](tools/expert-review/)

**2. Tested whether "quality" predicts anything.**
Level features (touch counts, formation time, tightness) and candle features (size, wicks, depth) were tested with a pre-registered structural equation model (R, lavaan; the latent factors failed the pre-set measurement criteria) and with out-of-year prediction. None predicted the outcome (AUC ≈ 0.47–0.50), and the 1,735 breaks behaved like matched random bars. Breaks I personally rated "clearly valid" did no better (49.7%, 328 breaks). → [RP-001 paper](studies/01-rp001-aoi-breakbar-sem/paper/paper.md), [study 06](studies/06-aoi-v8-detection/)

**3. Ran a pre-registered confirmation, and reported the failure.**
In exploration, breaks went the break direction 2.5 percentage points more often than non-break bars. The definition was frozen, the test was committed, and it was run once on untouched 2023–24 data: **−3.7 pt (95% CI −7.9 to +0.7)**. Not replicated. → [study 13](studies/13-rp010-1h-break-bias/)

**4. Found where the remaining signal lives, and why it can't be traded.**
A small bias concentrates in the first ~15 minutes after the break and is largest for strong candles that overshoot the level only slightly (+7.6 pt, exploration only). Entering at the close on that group earns +0.126R before costs and −0.071R after (612 trades). A simple model explains this: if the move after entry is unbiased, **E[R] = (δ − c) / s**, where δ is the push left at entry, c the cost and s the stop distance. Stops, targets and breakeven rules cannot fix a δ smaller than c. → [study 17](studies/17-rp014-relative-overshoot/), [study 18](studies/18-rp015-close-entry-trades/), [theory model](docs/method/theory-model.md)

## How the research was kept honest

- **Pre-registration.** Each study's plan, hypotheses and pass/fail criteria are committed before results exist, and the reports cite those commits. The full history (Oct–Dec 2026) is kept, with price data and personal trade records removed from every commit, so the order of plan and result can be checked with `git log` ([research process](docs/research-process.md)).
- **Sealed data.** Confirmation years (2023–24), hold-out months and new symbols are opened only once, after pre-registration. Every event is tagged with its period, events whose outcome window crosses a boundary are dropped, and each pipeline computes outcomes only for the periods it is allowed to open ([`src/breakout/splits.py`](src/breakout/splits.py)).
- **Every attempt counted.** All 1,051 configurations, good or bad, are in the studies' `trials.csv`, so a reader can judge how many shots were taken.
- **Baselines and costs.** Every result is compared with non-break bars or strength-matched random bars, with spreads charged on entry and exit.
- **Decisions on record.** Each choice, its reason and who made it is in the [decision log](docs/decision-log.md), including abandoned ideas.

## Built along the way

| Component | What it is |
|---|---|
| [`src/breakout/`](src/breakout/) | Shared library: level and break detection, 1-minute execution simulator, outcome labelling, features, time-split guard |
| [`studies/`](studies/) | 20 self-contained studies, each with plan, pipeline (`run_all.sh`), results and dated reports ([index](studies/README.md)) |
| [`tests/`](tests/) | pytest suite, including regression fingerprints that pin frozen algorithm versions; CI runs the fast tests and `mypy` on every push |
| [`tools/tradingview/`](tools/tradingview/), [`tools/mt5/`](tools/mt5/) | Pine Script indicators and a MetaTrader 5 expert advisor, checked against the Python implementation |
| [`tools/expert-review/`](tools/expert-review/) | Blind rating pages used to validate the detectors against my judgment |
| [`docs/algorithms/`](docs/algorithms/) | Specifications detailed enough to re-implement each algorithm without reading the code |

Stack: Python (pandas, NumPy, SciPy, statsmodels, semopy), R (lavaan), Pine Script, MQL5.

## Reproduce

```bash
pip install -e ".[dev]"            # or: pip install -r requirements.txt
mypy                              # type-check the shared library
python3 -m pytest -m "not slow"   # runs without price data; tests that need it are skipped
bash data/fetch_data.sh           # download and convert the price data (not redistributed; see data/README.md)
python3 -m pytest                 # full suite, including regression fingerprints (~4 min)
bash studies/13-rp010-1h-break-bias/pipeline/run_all.sh   # rebuild one study
```

## My role and the use of AI

I designed the research questions, the trading rules being tested, the pass/fail criteria and the data splits; I made every rating used to validate the detectors, and every go/no-go decision (each one is in the [decision log](docs/decision-log.md)). Much of the code, analysis and report writing was produced with Claude (Anthropic) working as a research assistant under the written rules in [`CLAUDE.md`](CLAUDE.md), which I reviewed and directed step by step.

## What's next

The research has moved from proving a mechanical edge to supporting discretionary decisions. Live breaks are logged before outcomes are known under a fixed [discussion protocol](docs/method/discussion-protocol.md), so my own judgment can be tested prospectively against the [discretionary manual](docs/method/discretionary-manual.md).

## Notes

- The library in `src/breakout/` is documented in English. The other documentation is mostly in Japanese. Studies 01, 04, 13 and 18 open with an English summary; the other study READMEs open with the question and the conclusion in Japanese.
- Price data is not included (provider terms); [`data/SHA256SUMS`](data/SHA256SUMS) lists the exact files used.
- This is research, not investment advice.
- License: code under MIT, text and figures under CC BY 4.0 (see [LICENSE](LICENSE)).
