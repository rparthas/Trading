# Pattern Detector Implementation Plan

**Status:** Draft for owner review
**Prepared:** 31 December 2026
**Scope:** Deterministic, auditable EOD pattern detection for the existing NIFTY 100 paper research engine.
**Source of strategy concepts:** [`TECHNICAL_ANALYSIS_HANDOFF.md`](TECHNICAL_ANALYSIS_HANDOFF.md). That handoff distinguishes definitions, illustrative heuristics, proposals, and unresolved decisions; this plan preserves those labels.

## 1. Goals and non-goals

### Goals

- Make pattern observations reproducible from an as-of date, input bars, detector version, and configuration.
- Separate pattern geometry/evidence from contextual interpretation, qualification gates, trade planning, and portfolio allocation.
- Record evidence and uncertainty, including missing history, ambiguous structure, and confirmation delay.
- Prevent future bars from changing what the detector could have known at a past decision time.
- Integrate incrementally with the current scan and paper-order path while retaining the existing detector as a versioned baseline.
- Keep outputs compatible with deterministic `NO_TRADE` behavior and auditable explanations.

### Non-goals

- Claim predictive edge or profitability, optimize thresholds on held-out data, or promote an unvalidated candidate to an active strategy.
- Add broker connectivity, real orders, intraday data requirements, a new UI, or automatic strategy changes.
- Implement rules from pending Lessons 4–7 as if they were approved strategy contracts.
- Change existing trading data, paper positions, current strategy configuration, or the existing detector in this planning task.

## 2. Current state (repository facts)

Facts below are grounded in the cited paths. Recommendations and unresolved choices are labeled separately in later sections.

| Fact | Repository evidence |
|---|---|
| The current public detector returns one best `PatternResult` or `None`; multi-candle results take precedence over single-candle results, then neutral standalone patterns are filtered by config. | [`patterns/detect.py`](../patterns/detect.py), [`models/trade.py`](../models/trade.py) |
| Single-bar families include marubozu, hammer/hanging man/shooting star, doji, and spinning top. Detectors use configured geometry and a prior-trend classifier. | [`patterns/single_candle.py`](../patterns/single_candle.py), [`patterns/trend.py`](../patterns/trend.py), [`config/strategy.yaml`](../config/strategy.yaml) |
| Multi-bar families include engulfing, harami, piercing/dark-cloud, and morning/evening star. They return the strongest candidate rather than preserving all overlaps. | [`patterns/multi_candle.py`](../patterns/multi_candle.py), [`patterns/detect.py`](../patterns/detect.py) |
| `PatternResult` has a pattern name, direction, strength, candle index, entry/stop references, and numeric validation map. It has no explicit evidence IDs, time availability, detector/config hash, or uncertainty state. | [`models/trade.py`](../models/trade.py) |
| Qualification filters bars through `scan_date`, detects one best pattern, then applies prior-trend, volume, support/resistance, stop alignment, R:R, and confirmatory Dow/MACD/RSI gates. Failed mandatory gates produce `NO_TRADE`. | [`strategy/qualification.py`](../strategy/qualification.py) |
| Dow-style evidence uses five-bar centered extrema and a range window that excludes the last five bars for the comparison range. Centered extrema require future bars relative to the pivot; this evidence is confirmatory in the configured strategy, but its historical availability is not represented. | [`patterns/dow.py`](../patterns/dow.py), [`config/strategy.yaml`](../config/strategy.yaml) |
| Trade plans derive entry/stop references from the chosen pattern, target from S/R and minimum R:R, then size from account/risk config. The current strategy YAML uses a ₹10,00,000 sizing account default, while the handoff describes ₹5,00,000 paper capital and `config/settings.yaml` has ₹5,00,000 initial capital. | [`strategy/trade_plan.py`](../strategy/trade_plan.py), [`strategy/position_sizing.py`](../strategy/position_sizing.py), [`config/strategy.yaml`](../config/strategy.yaml), [`config/settings.yaml`](../config/settings.yaml), [`docs/TECHNICAL_ANALYSIS_HANDOFF.md`](TECHNICAL_ANALYSIS_HANDOFF.md) |
| The staged EOD path generates candidates, filters risk, creates next-session pending orders, and evaluates fills against the next session open with gap cancellation and slippage configuration. The weekend helper skips weekends but not exchange holidays. | [`strategy/stages/generate_candidates.py`](../strategy/stages/generate_candidates.py), [`strategy/stages/apply_risk_constraints.py`](../strategy/stages/apply_risk_constraints.py), [`strategy/stages/generate_paper_orders.py`](../strategy/stages/generate_paper_orders.py), [`strategy/stages/evaluate_pending_orders.py`](../strategy/stages/evaluate_pending_orders.py) |
| `check_bar_exit` checks stop before target when both intrabar extremes cross, so daily OHLC cannot establish event order and the current shared rule resolves the ambiguity stop-first. | [`strategy/exit_rules.py`](../strategy/exit_rules.py), [`paper/positions.py`](../paper/positions.py) |
| The database already stores scan results, signal evaluations, strategy versions, orders, executions, positions, and audit events. New feature/event schemas can build on these repositories, but current schemas do not expose the full proposed event provenance contract. | [`data/db.py`](../data/db.py), [`data/database.py`](../data/database.py) |
| Tests cover baseline candle families and selected scan/paper behavior, but the current pattern tests do not exercise a causal pivot confirmation event contract. | [`tests/test_patterns.py`](../tests/test_patterns.py), [`tests/test_replay.py`](../tests/test_replay.py), [`tests/test_paper.py`](../tests/test_paper.py) |
| Documentation is inconsistent about CLI universe history: README text mentions NIFTY 50, while current strategy config and staged scan specify NIFTY 100. | [`README.md`](../README.md), [`config/strategy.yaml`](../config/strategy.yaml), [`strategy/stages/run_nifty100_scan.py`](../strategy/stages/run_nifty100_scan.py) |
| `docs/plan.md` described the original issue backlog. GitHub issues #2–#33 are closed, and #34–#44 now track detector-specific work from this plan. Broad closed predecessors are mapped below; none fully duplicates the new detector-specific acceptance criteria. | [Trading issue list](https://github.com/rparthas/Trading/issues) |

## 3. Recommended feature and detector contract

The following is a **recommendation**, not a claim about current implementation.

### 3.1 Feature record

Use an immutable typed record (Pydantic model or dataclass consistent with nearby project conventions) with at least:

```text
FeatureRecord
  feature_id: stable identifier
  symbol: canonical symbol
  family / feature_name: stable enum or versioned string
  direction: LONG | SHORT | NEUTRAL | UNKNOWN
  value: typed scalar/object, nullable
  unit: price | ratio | shares | sessions | categorical | none
  observed_at: bar/session date
  available_at: earliest decision timestamp when evidence is knowable
  source_bars: ordered bar keys or range, with data source/version reference
  parameters: fully resolved detector parameters
  detector_version, config_version, data_revision: provenance
  evidence_status: OBSERVED | CONFIRMED | AMBIGUOUS | INSUFFICIENT | INVALID
  confidence: optional calibrated/ordinal field; never treated as probability unless validated
  reason_codes: stable machine-readable evidence and limitation codes
```

Numeric fields that cannot be computed must be null with a reason code; zero must not stand in for missing, invalid, or undefined. Keep raw geometry independent of qualification. A pattern may exist even when volume/context/risk gates fail.

### 3.2 Detector interface

Recommended interface:

```python
detect(bars, *, as_of, context, config) -> list[PatternObservation]
```

`bars` must be sorted, validated OHLCV with explicit session keys. `as_of` controls visibility. `context` contains only features whose `available_at <= as_of`; detectors must not fetch, mutate, or inspect later bars. Return zero or more observations in stable sort order. Each observation contains family, direction, status, anchor/confirmation timestamps, evidence references, parameter snapshot, and optional trade-independent geometry. Detector errors/insufficient input become explicit status/reason records or a controlled error, never fabricated signals.

Keep a compatibility adapter that converts the selected approved observation to current `PatternResult` while downstream migration is staged. Do not retain “best by strength” as the new canonical interface: preserve overlapping evidence, and let a separately versioned policy select candidates deterministically.

## 4. Pattern families and evidence policy

### 4.1 Existing baseline families

First capture current behavior and thresholds unchanged under a named baseline detector version. Cover candle geometry and two/three-bar patterns already represented in [`config/strategy.yaml`](../config/strategy.yaml). Do not imply their historical thresholds were validated by the handoff.

### 4.2 Proposed causal structure families

Candidate additions from the handoff, each disabled until its conventions are reviewed:

- Confirmed swing high/low using a proposed 2-left/2-right pivot: anchor at session `t`, confirmation no earlier than `t+2` completed sessions. Persist both times.
- Trend structure states: higher-high/higher-low, lower-high/lower-low, range, transition, unknown. Track protected levels and explicit state transitions.
- Break of structure (BOS), change of character (CHoCH), range boundary break/re-entry, false-break lifecycle, and impulse/pullback depth.
- Support/resistance zones with constituent pivot evidence, zone parameters, and the date each constituent became available.
- Volume and candle features as context/evidence, not part of geometry unless the family definition explicitly says otherwise.

### 4.3 Uncertainty and evidence handling

- Preserve multiple observations when families overlap. Resolve candidate priority only in a deterministic policy with a stable tie-break key and version.
- Use `INSUFFICIENT` for warm-up/lookback shortage, `INVALID` for malformed bars, `AMBIGUOUS` for unresolved ties/outside bars or intrabar sequence, and `CONFIRMED` only when the defined confirmation rule is satisfied.
- Store negative evidence and failed gates (for example, wick crossed but close did not; pivot candidate awaiting right bars; low volume). `NO_TRADE` should remain explainable.
- Do not map detector strength to a probability or rank as expected return absent calibration on a separate dataset.
- When historical raw data is revised or adjusted, preserve data revision/source and make replay differences inspectable.

## 5. Trade integration and safeguards

Recommended data flow:

```text
validated as-of bars
  -> feature extraction
  -> all pattern observations + evidence
  -> contextual state
  -> strategy-specific qualification gates
  -> trade plan feasibility (entry/stop/target/costs)
  -> portfolio risk and allocation
  -> pending paper order for next eligible session
```

- Keep pattern detection trade-independent. Existing `qualify_trade` can initially consume the compatibility-selected observation while a new observation list is persisted alongside the scan.
- Preserve mandatory versus confirmatory semantics from [`strategy/qualification.py`](../strategy/qualification.py) and `config/strategy.yaml`. Unknown mandatory data fails closed; confirmatory evidence cannot override sizing or portfolio limits.
- Candidate plan must be rechecked at the next eligible open. Apply declared gap policy, costs/slippage and topology checks; no fill at the signal close. Keep order idempotency and audit trail.
- Treat short signals as synthetic paper research only, consistent with the synthetic-short boundary in [`docs/TECHNICAL_ANALYSIS_HANDOFF.md`](TECHNICAL_ANALYSIS_HANDOFF.md). No broker endpoint or claim of overnight cash-market executability.
- Do not adjust risk figures via an LLM. The explanation layer may cite observation/evidence/gate IDs only.
- Do not silently alter current priorities or thresholds. Version every strategy selection policy and record all rejected alternatives.

## 6. Data, availability, and lookahead rules

1. Define signal time as after the EOD bar for session `t` is complete and ingested. A close-based observation from `t` is unavailable before then.
2. At every detector call, enforce `bar.session <= as_of`; test this at API boundaries, not only in callers. Sort and deduplicate bars deterministically.
3. A centered pivot anchored at `t` cannot be emitted as confirmed until the right-side bars complete (for 2+2, `t+2`). Historical reports may show anchor time `t`, but must not backdate availability.
4. Use only prior completed bars in rolling baselines when a definition requires “preceding” volume/ATR. Record warm-up and missing sessions explicitly.
5. Corporate actions, symbol mapping, calendar gaps, stale data, and point-in-time universe membership must be represented or excluded with reason. Current CSV universe snapshots do not by themselves provide historical membership.
6. Daily OHLC does not reveal whether high or low happened first. For same-bar stop/target or trigger/stop ambiguity, keep the existing adverse-first policy or expose a declared sensitivity scenario; never assume favorable ordering.
7. Do not use current constituents for historical universe tests without an explicit survivorship-bias label. Use the handoff’s NIFTY 100 target only after point-in-time membership availability is resolved.

## 7. Architecture and migration

### Recommended modules

- `patterns/schema.py`: feature, evidence, observation, and provenance records.
- `patterns/features.py`: pure validated OHLCV-derived features.
- `patterns/detectors/`: baseline candle adapter and new independently testable family detectors.
- `patterns/selection.py`: deterministic strategy policy for choosing/retaining observations.
- `strategy/qualification.py`: consume observations and attach gate results without embedding geometry rules.
- `data/db.py` (or a focused repository module): versioned persistence for observations/evidence, linked to run and scan IDs; use migration tooling already present.
- CLI/reporting: show all candidates, selected candidate, uncertainty, and rejection reasons.

These names are proposed; preserve actual import compatibility until callers are migrated. Keep SQLite as the current persistence target and reuse the existing run, scan, signal, strategy-version, order, and audit concepts.

### Migration sequence

1. Snapshot fixtures and record baseline outputs without changing active config.
2. Add schema/interface and pure candle feature extraction; adapt existing detectors to emit observations while preserving current `PatternResult` behavior.
3. Persist observation provenance in an additive schema migration and link to existing scan/run IDs.
4. Add causal structure families behind an explicit disabled/experimental registry entry.
5. Add qualification adapters and report all evidence/gates; only switch a strategy version after owner review and equivalence checks.
6. Use the same detector/qualification contract in replay, backtest, and paper scan. Compare outputs under fixed data/config before research evaluation.

## 8. Independent issue-sized phases and acceptance criteria

The work units below link to created GitHub issues. Dependencies are local to this plan.

| ID | Work unit | GitHub issue | Depends on | Testable acceptance criteria |
|---|---|---|---|---|
| PD-01 | Baseline inventory and golden fixtures | [#34](https://github.com/rparthas/Trading/issues/34) | — | For fixed representative fixtures, current selected pattern, direction, strength, references, gates, and `NO_TRADE` outcome are recorded. No strategy/config/data mutation. Differences are reviewable. |
| PD-02 | Feature and observation schema | [#35](https://github.com/rparthas/Trading/issues/35) | — | Typed records validate provenance/status fields; missing values remain null with reasons; stable serialization round-trips; existing model callers continue to work. |
| PD-03 | Pure candle feature extraction | [#36](https://github.com/rparthas/Trading/issues/36) | PD-02 | Unit tests cover anatomy identity, bullish/bearish/neutral, zero range, malformed OHLC, NaN/infinite, and missing volume; invalid values cannot become valid pattern evidence. |
| PD-04 | Baseline detector adapter | [#37](https://github.com/rparthas/Trading/issues/37) | PD-01, PD-02, PD-03 | Every configured existing family emits observations matching PD-01 fixture outputs; overlap is retained; a compatibility selector reproduces prior one-result behavior exactly. |
| PD-05 | Evidence persistence and audit linkage | [#38](https://github.com/rparthas/Trading/issues/38) | PD-02 | Additive DB migration stores observation, evidence, detector/config/data versions and run/scan link; retry is idempotent; existing records remain readable. Related closed issue: [#5](https://github.com/rparthas/Trading/issues/5) covered broad storage foundations. |
| PD-06 | As-of/availability enforcement | [#39](https://github.com/rparthas/Trading/issues/39) | PD-02, PD-04 | Post-as-of bars cannot affect output; future-bar changes leave earlier results unchanged; a 2+2 pivot is unavailable before `t+2`. Related closed issue: [#19](https://github.com/rparthas/Trading/issues/19) covered general walk-forward leakage. |
| PD-07 | Causal swing and structure observations | [#40](https://github.com/rparthas/Trading/issues/40) | PD-06 | Tests cover ties, outside bars, insufficient right bars, HH/HL and LH/LL, unknown/range, protected-level breaks, and duplicate suppression. Semantics are versioned. |
| PD-08 | BOS, zones, and pullback lifecycles | [#41](https://github.com/rparthas/Trading/issues/41) | PD-07 | Tests cover close vs wick, gaps, zone provenance/availability, pullback math, false-break re-entry and future invariance. No family is enabled for qualification by default. |
| PD-09 | Qualification and explanation integration | [#42](https://github.com/rparthas/Trading/issues/42) | PD-04, PD-05 | Geometry remains separate from context/risk gates; every gate and failure links to evidence; unknown mandatory inputs fail closed; LLM on/off decisions and numeric fields match. Related closed issue: [#16](https://github.com/rparthas/Trading/issues/16) covered general signal/rejection diagnostics. |
| PD-10 | Replay/backtest/paper contract parity | [#43](https://github.com/rparthas/Trading/issues/43) | PD-06, PD-09 | Fixed replay and paper inputs yield identical observations/gates; next-session fill, gap cancellation, idempotency and ambiguous-bar behavior are covered; no same-session fill. Related closed issues: [#7](https://github.com/rparthas/Trading/issues/7), [#11](https://github.com/rparthas/Trading/issues/11). |
| PD-11 | Preregistered detector validation | [#44](https://github.com/rparthas/Trading/issues/44) | PD-10 and the provisional gates below | Chronological, leakage-free, cost-aware evaluation reports sample sizes, baselines, uncertainty, regimes and sensitivities; gates are fixed before held-out results; no automatic promotion. Related closed issues: [#18](https://github.com/rparthas/Trading/issues/18), [#19](https://github.com/rparthas/Trading/issues/19), [#22](https://github.com/rparthas/Trading/issues/22). |

Each issue is independently reviewable, keeps schema migrations additive, and includes focused tests. Existing broad issues were retained as related context rather than duplicated: #5 storage, #7 execution, #11 orchestration, #16 diagnostics, #18 experiments, #19 walk-forward, and #22 promotion controls.

## 9. Verification strategy

This section recommends verification; no tests were run as part of authoring this document.

- **Unit:** formula and boundary tests for each feature/family; invalid and insufficient evidence; deterministic ordering; serialization.
- **Causality:** append future bars and compare prior as-of output; assert availability timestamps; mutate only post-as-of bars and prove no historical decision changes.
- **Integration:** scan → observations → gates → plan → risk → pending order; rejected candidate reasons and no-trade states remain visible.
- **Persistence:** schema migration, idempotent retries, audit linkage, strategy/data version association, and read compatibility.
- **Parity:** one shared detector contract across historical replay/backtest and paper scan; fixed fixture outputs match.
- **Execution sensitivity:** gap through entry/stop, same-bar stop and target, missing/suspended bar, transaction costs, and conservative event ordering.
- **Research:** preregister strategy hypothesis, parameters, costs/fills, date splits, baselines and acceptance criteria; use chronological validation and untouched final test, then forward paper review. Detector correctness is not evidence of edge.

## 10. Conservative defaults for issue execution

Owner direction in this workspace resolves the detector baseline: use NIFTY 100 and the current ₹10,00,000 strategy `account_size` for sizing behavior. `config/settings.yaml` separately retains ₹5,00,000 as initial portfolio capital; no config or portfolio data was changed here.

For other choices the owner delegated, use these conservative conventions. They are versioned research conventions, not claims of edge:

- Retain existing candle families as a baseline and allow them to generate candidates only through the unchanged current strategy version. New structure families are experimental, observation-only, and disabled for qualification by default.
- Use the handoff’s proposed 2-left/2-right pivots. Require a unique extremum; ties and outside bars are `AMBIGUOUS`, with no confirmed pivot. Persist anchor and earliest-available timestamps separately.
- Build candidate levels from wicks and require a completed daily close beyond the level for a confirmed BOS. Wick-only moves remain non-confirming evidence.
- Keep all overlapping observations. Any single-candidate selector is a separately versioned deterministic policy; strength is not a probability or expected return.
- For trend structure, use the last two confirmed swing highs and lows; classify only when both sequences agree, otherwise use `RANGE`, `TRANSITION`, or `UNKNOWN` with explicit reason codes. Do not trade on those labels by themselves.
- For zones, use a fixed configurable tolerance of 0.5 × ATR(14) around confirmed pivots, using only ATR and pivots available as of the decision. This is a starting engineering convention for sensitivity testing, not an accepted profitable threshold.
- Define a false-break evidence lifecycle as a close outside a candidate range followed by a close back inside within the next two completed sessions. Record the event; do not create a reversal trade rule.
- Use the existing synthetic-short, next-session-open paper assumptions and existing stop-first same-bar ambiguity policy. Do not change fees, slippage, holding period, or risk limits in detector work.
- Use the existing provider/config for development fixtures and current scans. Until an authorized point-in-time membership series is available, evaluate the available universe with an explicit current-constituent survivorship label and make no unbiased NIFTY 100 performance claim; this limitation does not block detector engineering.
- Use a provisional promotion-to-forward-paper research gate: at least 100 closed OOS trades per direction; 95% moving-block-bootstrap interval for net expectancy with lower bound above zero; max drawdown no worse than 20%; profitability retained under 2× modeled transaction costs; then at least 90 trading sessions of forward paper with no unresolved data, accounting, or idempotency failures. Report “insufficient sample” when trade count is below the floor. These are conservative review defaults, not proof of future performance, and must be frozen before held-out evaluation.

## 11. Owner review notes

No decision blocks the issue set. The owner delegated defaults, so the plan selects the existing provider with a survivorship limitation and provisional quantitative research gates above. Those gates can be revised before the held-out evaluation starts; they must not be changed after results are inspected.

Owner workspace edits were incorporated: current NIFTY 100 and ₹10,00,000 strategy sizing baseline, delegated pattern-policy choices, and explicit request for new GitHub issues. Existing unrelated deletions of `docs/TA-reference.md`, `docs/plan.md`, and `docs/universe-management.md` were left untouched.

## 11. Source and evidence notes

- The learning handoff’s proposed 2+2 pivot, evidence labels, causal availability, geometry/context separation, and no-live-trading boundary are proposals or definitions as labeled there; they are not treated here as tested current behavior.
- Repository facts in Section 2 cite paths at the point of use. Handoff guidance is cited where used. Product choices and detector thresholds remain open where the handoff marks them pending or illustrative.
- This document is a design plan for review, not an implementation, a created issue list, or a claim that any pattern has predictive value.
