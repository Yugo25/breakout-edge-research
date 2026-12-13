"""Shared building blocks for testing the 1-hour breakout method.

| module     | contents                                                     | specification |
|------------|--------------------------------------------------------------|---------------|
| data       | price loading, ATR, resampling                               | docs/algorithms/README.md |
| splits     | time splits (exploration, confirmation, hold-out, forward)   | studies/01-rp001-aoi-breakbar-sem/plan.md §9 |
| aoi        | AOI detection (zones where reactions cluster) and break events | docs/algorithms/aoi-detection.md |
| eqlevel    | 1h equal highs/lows (method v1) and their confirmed breaks   | docs/algorithms/eq-break-method-v1.md |
| eqrebound  | 1h equal highs/lows from rebound swings (R6)                 | docs/algorithms/eq-rebound.md |
| exec_ltf   | lower-timeframe (1m/5m) execution simulator                  | docs/algorithms/eq-break-method-v1.md §4-§7 |
| features   | break-bar measures and covariates                            | docs/algorithms/features.md |
| outcomes   | trade outcomes (+1R/+2R reached, net R, extension)           | docs/algorithms/outcome-rules.md |
| baseline   | matched random bars for comparison                           | docs/algorithms/validation-methods.md |

The specifications in docs/ are written in Japanese; this library's docstrings summarise
them in English.
"""
