# Detector validation preregistration

**Protocol ID:** `PD-11-structure-observation-v1`  
**Protocol version:** 1  
**Frozen before held-out evaluation:** 31 December 2026  
**Status:** Protocol recorded; no held-out evaluation has been run.

## Hypothesis and scope

The hypothesis is that a separately versioned candidate policy using causal confirmed structure observations may improve after-cost expectancy versus the unchanged legacy candle detector. This is a research hypothesis, not an edge claim. Structure observations remain experimental and disabled for qualification; no active strategy is switched by this protocol.

Candidate detector versions and parameters are fixed as follows:

- Swing pivots use two completed bars on each side and require a unique high or low. Ties and outside bars are ambiguous and do not create confirmed pivots.
- A break candidate uses a wick-derived confirmed level. A completed close beyond the level confirms the break; wick-only crossings remain non-confirming evidence.
- Zone tolerance is 0.5 times ATR(14), using only values available at the decision time.
- A false break is a completed close outside the candidate range followed by a completed close back inside within the next two sessions.
- Pullback depth is retracement divided by impulse range. Invalid or over-range retracements remain evidence and create no trade rule.
- These families stay observation-only until a separate, versioned selection policy is explicitly approved.

## Chronological split and leakage controls

The development window is 1 January 2014 through 31 December 2020. The validation window is 1 January 2021 through 31 December 2022. The untouched OOS window is 1 January 2023 through 31 December 2026. Parameters, exclusions, candidate selection, costs, fills, and the baseline must not be changed after OOS results are inspected. Any protocol change requires a new version and a new untouched OOS period.

Each detector call is limited to bars at or before that session's completed EOD decision. Pivot availability begins at the second completed right-side bar. Signals enter at the next eligible session open. The existing adverse-first daily OHLC policy resolves ambiguous stop/target bars. Replay does not write to the primary portfolio.

## Baseline, costs, and exclusions

Compare against the unchanged legacy candle detector and current strategy version. Keep long and short results separate. Use 0.05% transaction cost per side and 0.05% slippage per side for the preregistered research calculation, with a 2x cost stress. These assumptions apply to this research report and do not change paper execution settings or fee configuration.

Use the available NIFTY 100 current constituent series and label results current-constituent and survivorship-biased. Point-in-time membership is unavailable, so do not make an unbiased NIFTY 100 performance claim. Exclude malformed or stale bars and record symbol/data exclusions with reason and counts. Missing price, volume, cost, revision, or availability evidence fails closed and is reported.

## Metrics and provisional review gate

Report closed trade counts, net expectancy, a 95% moving-block-bootstrap interval (five consecutive closed trades per block, 2,000 replicates, fixed seed 34,044), maximum drawdown, 2x-cost expectancy, and results by supplied market regime for each direction. Report as-of cutoff, pivot delay, future-bar invariance, and next-session-entry checks. If regime labels are unavailable, state that they were not supplied. Compare each candidate to the baseline on the same dates and fill/cost assumptions.

The provisional gate requires at least 100 closed OOS trades per direction, a positive lower bound of the 95% moving-block-bootstrap interval for net expectancy, maximum drawdown no worse than 20%, and positive expectancy under 2x modeled costs. If either direction has fewer than 100 trades, report **insufficient sample**. Passing these calculations only permits a 90 trading-session forward paper review. The forward period must have no unresolved data, accounting, or idempotency failures. Promotion still requires explicit owner approval; there is no automatic promotion path.

## Evaluation record

No development, validation, OOS, or forward-paper result is asserted in this protocol. `strategy.detector_validation.evaluate_preregistered_study` produces a deterministic report from supplied closed trades and emits `insufficient_sample` when the per-direction floor is not met. The report is an evaluation aid, not evidence that a detector is profitable.
