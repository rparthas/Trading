# **Trading Algorithm Research & Red-Team Platform**



Architecture finalized

CLI-first

Paper trading only



The finalized architecture will use:

| Decision            | Final choice                          |
| ------------------- | ------------------------------------- |
| Initial capital     | ₹5,00,000                             |
| Universe            | NIFTY 100                             |
| Trading directions  | Long and short                        |
| Trading timeframe   | Daily EOD                             |
| Interface           | Python CLI                            |
| Execution           | Automated paper trading               |
| Short-selling model | Synthetic short positions             |
| Database            | SQLite                                |
| Scheduler           | macOS launchd                         |
| Experiments         | Isolated experimental portfolios      |
| Strategy changes    | Explicitly versioned, never automatic |

The product boundary is important: this is a research simulator, not a brokerage execution system. Long and short signals can both be evaluated, but short positions are initially synthetic. The simulator must not imply that every simulated short is executable in the Indian cash market.

## **1. Final architecture**

**Daily EOD scheduler / Manual CLI**

**Trading Orchestrator**

Data validation → Position refresh → Pending fills → Scan → Orders → Reporting

**Strategy Engine**

Long/short signals, indicators, patterns, qualification

**Portfolio Engine**

Capital, exposure, risk, synthetic execution

**SQLite — Persistent State**

Main paper portfolio + independent experiment portfolios + audit trail

**Research & Red-Team Layer**

Walk-forward tests, regime analysis, performance attribution, adversarial scenarios

**Architectural constraint:** The existing Python strategy and data modules remain the starting point. We should not introduce Rust, Tauri, FastAPI, or a new UI as part of this initiative.

The existing Streamlit interface can remain temporarily for historical comparison, but the CLI becomes the authoritative operational entry point.

## **2. GitHub issue backlog**

The backlog below is structured as six epics and 21 implementation issues. Each issue includes scope, implementation guidance, dependencies and testable acceptance criteria.

The recommended labels are:

- `epic:foundation`
- `epic:paper-trading`
- `epic:automation`
- `epic:analytics`
- `epic:red-team`
- `epic:reliability`

# Epic 1 — CLI and Research Platform Foundation



## Issue 1. Establish a CLI-first application architecture

**Labels:** `epic:foundation`, `priority:P0`

**Description**

Introduce a full command-line interface as the primary entry point for Trading Analyst Agent.

The application should support daily automated execution, individual strategy operations, portfolio inspection, historical analysis, and research experiments without requiring Streamlit.

Use Typer or an equivalent Python CLI framework.

Suggested commands:

```
trading init

trading scan
trading scan --date 2026-11-30

trading analyze RELIANCE.NS

trading paper status
trading paper positions
trading paper orders
trading paper refresh

trading portfolio report
trading portfolio history

trading backtest

trading experiment list
trading experiment run

trading run-daily
trading run-history

trading config show
trading health
```

**Implementation requirements**

- Create a dedicated CLI entry point in `pyproject.toml`.
- Keep CLI commands thin; business logic belongs in domain/service modules.
- Reuse existing `strategy/`, `data/`, `backtest/`, `indicators/`, `patterns/`, and `paper/` modules.
- Support human-readable terminal output.
- Support `--format json` for machine-readable output.
- Support `--date`, `--config`, `--verbose`, and `--dry-run`.
- Return meaningful process exit codes.
- Support invocation from any working directory.
- Preserve Streamlit temporarily without making it a dependency of the CLI.

**Acceptance criteria**

1. All primary operations are accessible through CLI commands.
2. Commands do not require Streamlit initialization.
3. JSON output conforms to documented schemas.
4. CLI failures produce useful messages and non-zero exit codes.
5. Existing tests continue to pass.


## Issue 0: Remove Streamlit UI and Retire the Legacy Dashboard

Priority: P0
Epic: CLI and Research Platform Foundation

Objective

Completely remove the existing Streamlit application and its associated UI dependencies so that the project has one authoritative interface: the Python CLI.

The Streamlit prototype was useful for initial exploration, but retaining it alongside the new CLI-based platform could create confusion about which interface, workflows, and state are authoritative.

Scope

Remove Streamlit application

Delete Streamlit entry points and page implementations under ui/ and any other Streamlit-specific modules.

Remove dashboard, scanner, analysis, backtest, and journal pages.

Remove Streamlit-specific configuration and assets that are no longer needed.

Remove dependencies

Remove streamlit and UI-only dependencies from project dependency files.

Remove obsolete UI-related development and runtime configuration.

Verify that the application installs and runs without Streamlit.

Preserve reusable business logic

Do not delete or rewrite strategy, indicator, pattern, data, backtest, risk, or paper-trading logic merely because it was previously called by the UI.

Extract reusable logic from UI modules before deleting them.

Preserve any useful manual journal functionality only if it has a clearly defined replacement in the CLI or portfolio ledger.

Establish CLI as the sole interface

All supported workflows must be accessible through documented CLI commands.

Update README, setup instructions, developer documentation, and examples.

Remove references to launching or using the Streamlit application.

Clean up and validate

Remove obsolete UI tests and replace them with CLI-level tests where functionality must remain supported.

Search the repository for stale Streamlit imports, references, scripts, and configuration.

Ensure no core module imports UI code.

Acceptance Criteria

No Streamlit application entry point or UI pages remain.

Streamlit is absent from runtime and development dependencies.

No core business logic depends on Streamlit.

All retained workflows are accessible through the CLI.

README and developer documentation describe the CLI-only workflow.

Existing strategy, data, backtest, and paper-trading tests continue to pass.

New CLI tests cover the workflows replacing retained UI functionality.

A clean installation can initialize and run the CLI without installing Streamlit.

Repository-wide search finds no active Streamlit imports or launch instructions.

Out of Scope

Building a replacement web interface.

Introducing Tauri, FastAPI, or another UI framework.

Reworking strategy algorithms as part of this cleanup.

Definition of Done

A developer can clone the repository, install its dependencies, initialize the ₹5,00,000 paper portfolio, and run the complete research and paper-trading workflow using documented CLI commands alone.
---

## Issue 2. Introduce environment and strategy configuration management

**Labels:** `epic:foundation`, `priority:P0`

**Description**

Create separate configuration domains for market data, strategy parameters, portfolio settings, paper execution, and research experiments.

Initial configuration:

```
portfolio:
  name: primary-paper
  initial_capital: 500000
  currency: INR

universe:
  name: nifty100
  symbols_source: config/nifty100.csv

strategy:
  version: "1.0.0"
  timeframe: 1d

risk:
  max_risk_per_trade_pct: 0.5
  max_position_pct: 10
  max_open_positions: 5
  max_gross_exposure_pct: 100

execution:
  mode: paper
  fill_policy: next_session_open
  slippage_bps: 10
  brokerage_enabled: true

short_selling:
  enabled: true
  model: synthetic
  max_short_exposure_pct: 50
  borrow_cost_annual_pct: 0

research:
  isolated_portfolios: true
  auto_promote_experiments: false
```

These are initial research defaults, not optimized trading parameters.

**Implementation requirements**

- Use validated configuration models.
- Separate strategy configuration from portfolio configuration.
- Support environment-specific configuration.
- Allow CLI overrides without modifying configuration files.
- Assign configuration versions or hashes.
- Persist immutable configuration snapshots for every run.
- Make initial capital configurable per portfolio.
- Preserve backward compatibility with the existing `config/strategy.yaml` where practical.
- Explicitly migrate the existing ₹10 lakh prototype account default to the new ₹5 lakh primary portfolio default.

**Acceptance criteria**

1. Invalid configuration fails before scanning or trading.
2. Strategy and portfolio parameters can change independently.
3. Every run records its effective configuration.
4. Experiments cannot modify primary portfolio configuration.
5. Changing initial capital does not require source-code changes.

---

## Issue 3. Configure and validate the NIFTY 100 universe

**Labels:** `epic:foundation`, `priority:P0`

**Description**

Replace the default NIFTY 50 universe with NIFTY 100.

Create a validated universe configuration and symbol registry.

Requirements:

- Create `config/nifty100.csv`.
- Store canonical NSE symbols and market-data provider symbols separately.
- Validate symbol uniqueness.
- Validate symbol format.
- Report missing or invalid symbols.
- Record universe version and membership snapshot date.
- Support loading a custom symbol universe.
- Do not assume that the current NIFTY 100 membership represents historical membership.

**Implementation considerations**

Introduce a universe abstraction rather than hardcoding NIFTY 100 inside the scanner.

Suggested interface:

```
class UniverseProvider:
    def get_symbols(self, as_of_date):
        ...

    def get_version(self):
        ...
```

Initially, current membership is acceptable for paper trading, but historical backtests must explicitly disclose whether they use current or historical constituents.

**Acceptance criteria**

1. The default scan uses NIFTY 100.
2. Universe contains exactly the validated configured members.
3. Duplicate symbols are rejected.
4. Universe membership is recorded in every scan.
5. Custom universes can be loaded without changing strategy code.
6. Historical tests disclose survivorship-bias limitations.

---

## Issue 4. Introduce persistent research and trading storage

**Labels:** `epic:foundation`, `priority:P0`

**Description**

Introduce SQLite as the persistent storage layer for the CLI research platform.

Suggested entities:

- portfolios
- portfolio_snapshots
- orders
- executions
- positions
- transactions
- daily_equity
- trading_runs
- scan_results
- signal_evaluations
- strategy_versions
- experiment_definitions
- experiment_runs
- audit_events

Requirements:

- Versioned schema migrations.
- Repository abstraction.
- Transactional writes.
- Stable entity identifiers.
- Foreign-key constraints.
- Explicit timestamps.
- Decimal-safe financial accounting.
- Immutable historical execution and transaction records.

Avoid using floating-point arithmetic for monetary ledger calculations. Use Decimal or an equivalent fixed-precision representation.

**Acceptance criteria**

1. Database is initialized through `trading init`.
2. Schema migrations are repeatable and tested.
3. Portfolio state survives application restarts.
4. Related financial state changes are committed atomically.
5. Historical transactions cannot be silently overwritten.
6. A database backup and restore test is included.

# Epic 2 — Paper Trading and Portfolio Simulation

## Issue 5. Implement the portfolio accounting engine

**Labels:** `epic:paper-trading`, `priority:P0`

**Description**

Implement a persistent portfolio engine independent of the existing manual journal.

Initialize the primary paper portfolio with ₹5,00,000.

The engine must maintain:

- Initial capital.
- Available cash.
- Reserved cash.
- Long market value.
- Short market exposure.
- Realized P&L.
- Unrealized P&L.
- Transaction costs.
- Borrowing costs.
- Total equity.
- Gross exposure.
- Net exposure.

Define portfolio equity consistently:

```
Equity =
    Cash
    + Long Market Value
    - Short Market Liability
    + Other Ledger Adjustments
```

Define cash treatment and short collateral explicitly. Do not count short-sale proceeds as free cash while also ignoring the corresponding liability.

Support multiple portfolios with independent balances and trading histories.

**Acceptance criteria**

1. Primary portfolio initializes with exactly ₹5,00,000.
2. Long and short positions reconcile correctly.
3. Cash, liabilities, and equity reconcile after every transaction.
4. Realized and unrealized P&L are separate.
5. Transaction and borrowing costs are accounted for.
6. Historical equity can be reconstructed from ledger entries.
7. Manual journal entries do not modify portfolio accounting.

---

## Issue 6. Implement long and short paper order execution

**Labels:** `epic:paper-trading`, `priority:P0`

**Description**

Implement deterministic simulated order execution for both LONG and SHORT positions.

Support:

- Buy to open long.
- Sell to close long.
- Sell to open synthetic short.
- Buy to cover synthetic short.
- Next-session-open fills.
- Configurable slippage.
- Configurable transaction costs.
- Order rejection.
- Partial execution as a future extension, if required by the execution model.

Initial execution assumptions:

- Signals are generated after EOD data is available.
- New orders execute at the next trading session's open.
- Existing positions are evaluated using subsequent daily OHLC data.
- Missing next-session data leaves an order pending.
- Gap-through-stop scenarios must use actual available execution prices rather than assumed stop prices.

For short positions, implement:

```
Gross short P&L =
    (Entry Price - Exit Price) × Quantity
```

For long positions:

```
Gross long P&L =
    (Exit Price - Entry Price) × Quantity
```

Both must account for costs.

Short positions are synthetic research positions. Do not claim they represent real Indian cash-market borrow availability or actual broker execution.

**Acceptance criteria**

1. Long and short execution use correct directional P&L.
2. Execution prices are reproducible.
3. Orders never fill using future information.
4. Missing data does not result in fabricated fills.
5. Slippage and transaction costs are applied consistently.
6. Short positions create appropriate liabilities and collateral requirements.
7. Every order and execution is persisted with an audit trail.

---

## Issue 7. Implement portfolio-aware risk and position sizing

**Labels:** `epic:paper-trading`, `priority:P0`

**Description**

Integrate strategy position sizing with the actual portfolio state.

A qualified signal should not automatically become an executable order.

The portfolio risk engine must independently approve or reject the order.

Initial constraints:

- Maximum planned risk per trade: 0.5% of equity.
- Maximum position allocation: 10% of equity.
- Maximum open positions: 5.
- Maximum gross exposure: 100% of equity.
- Maximum short exposure: 50% of equity.

These should be configurable.

For every proposed trade, calculate:

1. Risk-based quantity.
2. Allocation-based quantity.
3. Available-cash or collateral-based quantity.
4. Exposure-based quantity.
5. Final permitted quantity.

Use the smallest permissible quantity.

Requirements:

- Apply risk constraints to long and short positions.
- Evaluate portfolio-wide exposure, not just individual trade size.
- Handle simultaneous signals deterministically.
- Prevent duplicate open positions per symbol.
- Support configurable long/short exposure limits.
- Record rejection reasons.

**Acceptance criteria**

1. No trade exceeds configured limits.
2. Long and short risk calculations are independently tested.
3. Available capital is re-evaluated before execution.
4. Simultaneous signals do not over-allocate capital.
5. Risk rejections are visible in daily diagnostics.
6. Strategy qualification is not modified by portfolio rejection.

---

## Issue 8. Implement automated paper position lifecycle management

**Labels:** `epic:paper-trading`, `priority:P0`

**Description**

Automatically manage open positions during every daily run.

Reuse and review the existing logic in:

- `paper/positions.py`
- `strategy/exit_rules.py`
- `backtest/engine.py`

Support:

- Stop-loss exit.
- Target exit.
- Maximum holding-period exit.
- Manual close.
- Mark-to-market valuation.
- Unrealized P&L.
- Realized P&L.
- Exit reason.

Both long and short positions must be supported.

Define deterministic handling for:

- Gap through stop.
- Gap through target.
- Stop and target touched in the same candle.
- Missing daily bar.
- Trading suspension.
- Corporate actions.

Use a conservative documented assumption when daily OHLC cannot establish the sequence of intraday events.

**Acceptance criteria**

1. Existing positions are refreshed using valid EOD data.
2. Long and short stop/target rules work correctly.
3. Gap scenarios are handled explicitly.
4. Exit behavior is shared with the backtesting engine.
5. Each position transition creates an audit event.
6. Closed positions are immutable except through an explicit correction mechanism.

---

## Issue 9. Implement paper order and position inspection commands

**Labels:** `epic:paper-trading`, `priority:P1`

**Description**

Expose the paper portfolio through dedicated CLI commands.

```
trading paper status

trading paper positions
trading paper positions --direction SHORT
trading paper positions --status CLOSED

trading paper orders
trading paper orders --status PENDING

trading paper close POSITION_ID --price 1250
trading paper refresh
```

Display:

- Position ID.
- Symbol.
- Direction.
- Entry price.
- Current mark.
- Stop and target.
- Quantity.
- Unrealized P&L.
- Realized P&L.
- Holding days.
- Portfolio exposure.

Require confirmation for manual close unless an explicit non-interactive option is supplied.

**Acceptance criteria**

1. Open and closed positions can be inspected.
2. Long and short positions are distinguishable.
3. Manual close creates an auditable transaction.
4. CLI commands cannot bypass portfolio constraints.
5. JSON output is supported.

# Epic 3 — EOD Automation and Operational Reliability

## Issue 10. Implement the daily trading orchestrator

**Labels:** `epic:automation`, `priority:P0`

**Description**

Implement a unified EOD workflow.

Suggested sequence:

1. Determine the latest completed NSE trading session.
2. Fetch missing market data.
3. Validate universe completeness and data quality.
4. Evaluate existing pending orders against session opening prices.
5. Refresh existing positions against the completed daily session.
6. Evaluate newly opened positions using a documented same-session exit policy.
7. Run the NIFTY 100 strategy scan.
8. Generate long and short candidates.
9. Apply portfolio risk constraints.
10. Generate paper orders for the next session.
11. Persist decisions and run metadata.
12. Calculate portfolio equity.
13. Generate daily research report.

Execution phases must be explicit so that an order created after today's close cannot accidentally fill using today's open or close.

The workflow should expose independently executable stages for debugging and testing.

**Acceptance criteria**

1. `trading run-daily` executes the complete workflow.
2. Data validation failure blocks new orders.
3. Existing positions can still be safely processed where required data is available.
4. Each stage records status and duration.
5. A unique run ID is generated.
6. Partial failures are reported without misrepresenting the run as successful.
7. The workflow is reproducible from its recorded inputs.

---

## Issue 11. Implement idempotent daily execution and recovery

**Labels:** `epic:automation`, `priority:P0`

**Description**

Ensure daily execution is safe under repeated invocation, retries, crashes, and interrupted runs.

Requirements:

- Deterministic trading-date run identity.
- Unique signal identity.
- Unique order identity.
- Execution idempotency keys.
- Persistent stage state.
- Recovery of incomplete runs.
- Locking to prevent concurrent portfolio mutations.
- Explicit force-reprocess functionality.

A duplicate invocation must not create another order or transaction for an already processed signal.

A forced reprocess must never silently delete or rewrite historical fills.

**Acceptance criteria**

1. Repeated execution does not duplicate trades.
2. Interrupted runs can resume safely.
3. Concurrent executions cannot mutate the same portfolio simultaneously.
4. Every recovery attempt is recorded.
5. Reprocessing does not corrupt historical accounting.

---

## Issue 12. Implement macOS launchd scheduling

**Labels:** `epic:automation`, `priority:P1`

**Description**

Add automated EOD scheduling using macOS launchd.

Suggested commands:

```
trading scheduler install
trading scheduler status
trading scheduler run-now
trading scheduler uninstall
```

Requirements:

- Generate a launchd plist.
- Use the project's Python environment.
- Execute `trading run-daily`.
- Schedule after the NSE session and data availability.
- Use configurable execution time.
- Write rotating stdout/stderr logs.
- Prevent overlapping execution.
- Detect missed runs.
- Support recovery on the next available invocation.
- Document installation and troubleshooting.

Do not hardcode a path that only works on the developer's machine.

**Acceptance criteria**

1. Scheduled execution works without an open terminal.
2. Scheduler uses the correct project environment.
3. Logs are retained and accessible.
4. Overlapping runs are prevented.
5. Missed runs are detected.
6. Manual and scheduled execution share identical business logic.

# Epic 4 — Portfolio and Strategy Analytics

## Issue 13. Implement portfolio performance reporting

**Labels:** `epic:analytics`, `priority:P1`

**Description**

Implement historical and current portfolio reporting.

Calculate:

- Initial capital.
- Current cash.
- Long market value.
- Short market liability.
- Total equity.
- Realized P&L.
- Unrealized P&L.
- Daily returns.
- Cumulative returns.
- CAGR.
- Maximum drawdown.
- Gross exposure.
- Net exposure.
- Transaction costs.
- Borrowing costs.

Support:

```
trading portfolio report
trading portfolio report --date 2026-11-30
trading portfolio history
trading portfolio drawdown
```

Clearly distinguish portfolio returns from strategy-level trade returns.

**Acceptance criteria**

1. Metrics reconcile with the portfolio ledger.
2. Long and short valuation is correct.
3. Returns use a consistent equity methodology.
4. Drawdown is calculated from historical equity peaks.
5. Reports are reproducible.
6. Historical results can be exported as JSON and CSV.

---

## Issue 14. Implement strategy-level performance attribution

**Labels:** `epic:analytics`, `priority:P1`

**Description**

Analyze algorithm performance independently of portfolio-level accounting.

Calculate:

- Qualified signals.
- Executed trades.
- Rejected orders.
- Win rate.
- Average win.
- Average loss.
- Expectancy.
- Profit factor.
- Maximum drawdown.
- Average holding period.
- Average realized R-multiple.
- Consecutive wins/losses.
- Trade frequency.

Segment results by:

- Pattern.
- Direction.
- Market regime.
- Qualification gate.
- Holding period.
- Long versus short.
- Entry and exit type.

Do not combine long and short results without also reporting them separately.

**Acceptance criteria**

1. Metrics use closed trades for closed-trade statistics.
2. Open positions are reported separately.
3. Long and short results are independently available.
4. Segmentation uses consistent denominators.
5. Low sample sizes are flagged.
6. Attribution is reproducible for a given strategy version.

---

## Issue 15. Implement signal and rejection diagnostics

**Labels:** `epic:analytics`, `priority:P1`

**Description**

Persist the full evaluation evidence for every NIFTY 100 symbol during every scan.

Record:

- Symbol.
- Scan date.
- Detected pattern.
- Direction.
- Prior trend.
- Volume confirmation.
- Support/resistance.
- Dow structure.
- MACD.
- RSI.
- Risk/reward.
- Qualification outcome.
- Failed gates.
- Proposed trade plan.
- Data timestamp.
- Strategy version.

Distinguish:

- No pattern.
- Strategy rejection.
- Portfolio risk rejection.
- Execution rejection.
- Missing or invalid market data.

Suggested commands:

```
trading diagnostics daily
trading diagnostics symbol RELIANCE.NS
trading diagnostics rejections
trading diagnostics signals --direction SHORT
```

**Acceptance criteria**

1. Qualified and rejected evaluations are persisted.
2. Every evaluation is traceable to a strategy version.
3. Portfolio rejections are not confused with strategy rejections.
4. Historical diagnostics are immutable.
5. Diagnostics can be compared across strategy versions.

# Epic 5 — Red-Team and Experimental Research

## Issue 16. Implement isolated experimental portfolios

**Labels:** `epic:red-team`, `priority:P0`

**Description**

Create an isolated portfolio mechanism for strategy experiments.

Each experiment must have its own:

- Portfolio ID.
- Initial capital.
- Cash balance.
- Open positions.
- Orders.
- Executions.
- Equity history.
- Configuration snapshot.
- Strategy version.
- Performance metrics.

The default experiment capital should be configurable and initially set to ₹5,00,000 for direct comparison with the primary portfolio.

The primary paper portfolio and experimental portfolios must never share financial state.

An experiment must not:

- Modify the primary portfolio.
- Reuse primary portfolio positions.
- Consume primary portfolio cash.
- Modify the active strategy configuration.
- Automatically promote its strategy parameters.

Suggested commands:

```
trading experiment create baseline
trading experiment list

trading experiment run EXPERIMENT_ID

trading experiment status EXPERIMENT_ID
trading experiment report EXPERIMENT_ID

trading experiment compare EXPERIMENT_A EXPERIMENT_B
```

**Acceptance criteria**

1. Each experiment has an independent portfolio ledger.
2. Experiments cannot modify the primary portfolio.
3. Experiment capital is independently configurable.
4. Strategy and execution assumptions are snapshotted.
5. Experiments are reproducible.
6. Experiment results can be compared with the primary baseline.

---

## Issue 17. Implement strategy parameter experiments

**Labels:** `epic:red-team`, `priority:P1`

**Description**

Build an experiment runner for testing alternative strategy configurations.

Parameters to experiment with:

- Minimum risk/reward.
- Volume threshold.
- RSI thresholds.
- MACD confirmation.
- Moving-average periods.
- Support/resistance tolerance.
- Maximum holding period.
- Position-sizing parameters.
- Long/short enablement.
- Direction-specific strategy parameters.

Every experiment must run inside an isolated experimental portfolio.

Capture:

- Experiment ID.
- Baseline strategy version.
- Parameter overrides.
- Universe version.
- Historical data range.
- Initial capital.
- Transaction costs.
- Slippage.
- Borrowing costs.
- Execution policy.
- Results.

Avoid evaluating configurations solely by maximum historical returns.

**Acceptance criteria**

1. Multiple configurations can be evaluated independently.
2. Experiment execution does not modify the primary portfolio.
3. All assumptions are recorded.
4. Identical inputs produce identical results.
5. Results can be ranked by multiple risk-adjusted metrics.
6. No experiment automatically modifies production configuration.

---

## Issue 18. Implement walk-forward and out-of-sample validation

**Labels:** `epic:red-team`, `priority:P1`

**Description**

Introduce chronological walk-forward validation to test strategy generalization.

Support configurable:

- Development window.
- Validation window.
- Out-of-sample window.
- Rolling or expanding windows.
- Evaluation frequency.

Example:

```
Development: 2021–2023
Validation: 2024
Out-of-sample: 2025
```

Requirements:

- Never use future information in earlier decisions.
- Do not optimize parameters using the final evaluation window.
- Include realistic transaction costs and slippage.
- Include both long and short results.
- Compare against the baseline.
- Record the universe membership methodology.

The framework must explicitly report limitations caused by using current NIFTY 100 constituents for historical testing.

**Acceptance criteria**

1. Evaluation windows are chronological.
2. Out-of-sample results are isolated.
3. No future data leaks into historical decisions.
4. Long and short performance are reported separately.
5. Performance degradation between windows is measurable.
6. Results are linked to experiment IDs.

---

## Issue 19. Implement market-regime classification and attribution

**Labels:** `epic:red-team`, `priority:P2`

**Description**

Introduce deterministic market-regime classification for research.

Initial regimes:

- Bullish.
- Bearish.
- Sideways.
- High volatility.
- Low volatility.

Use historical index data and explainable technical rules.

Evaluate:

- Signal frequency per regime.
- Long performance per regime.
- Short performance per regime.
- Pattern effectiveness.
- Win rate.
- Expectancy.
- Maximum drawdown.
- Exposure.

Initially, regime classification is diagnostic only. It must not change trade qualification or execution.

**Acceptance criteria**

1. Historical sessions have reproducible regime classifications.
2. Only information available at each session is used.
3. Long and short results are separated.
4. Regime rules are configurable and versioned.
5. Diagnostic classification does not alter trading decisions.

---

## Issue 20. Implement adversarial algorithm and portfolio tests

**Labels:** `epic:red-team`, `priority:P1`

**Description**

Build deterministic adversarial test scenarios that challenge the strategy and paper execution engine.

Required scenarios:

1. Sudden bullish price gap.
2. Sudden bearish price gap.
3. Extreme volatility.
4. Low trading volume.
5. Missing OHLCV data.
6. Duplicate market-data bars.
7. Incorrect adjusted-price history.
8. Stop and target touched in the same candle.
9. Consecutive losing trades.
10. Multiple simultaneous long signals.
11. Multiple simultaneous short signals.
12. Long and short signals competing for capital.
13. Insufficient short collateral.
14. Repeated daily scheduler execution.
15. Market suspension.
16. Stale market data.
17. Large overnight gaps against short positions.
18. Corporate actions during an open position.

Use synthetic OHLCV fixtures and controlled portfolio state.

Where appropriate, use property-based tests to verify invariants such as:

- Portfolio equity reconciliation.
- No duplicate executions.
- Risk-limit enforcement.
- Correct directional P&L.
- Cash and collateral non-negativity.
- Idempotent transaction processing.

**Acceptance criteria**

1. Every scenario has deterministic expected outcomes.
2. Long and short behavior is tested independently.
3. Portfolio invariants are continuously tested.
4. No invalid execution is silently accepted.
5. Adversarial tests run in CI.

---

## Issue 21. Implement strategy version comparison and promotion controls

**Labels:** `epic:red-team`, `priority:P2`

**Description**

Implement a framework for comparing strategy versions under identical historical conditions.

Compare:

- Total return.
- CAGR.
- Maximum drawdown.
- Sharpe ratio.
- Sortino ratio.
- Win rate.
- Profit factor.
- Expectancy.
- Number of trades.
- Exposure.
- Transaction costs.
- Long versus short contribution.

Provide trade-level comparison:

- Added signals.
- Removed signals.
- Changed direction.
- Changed entry.
- Changed stop.
- Changed target.
- Changed quantity.
- Changed rejection reason.

A strategy must never be promoted automatically based solely on historical returns.

Promotion should require explicit user approval and produce a new immutable strategy version.

**Acceptance criteria**

1. Two strategy versions can be compared using identical data and assumptions.
2. Results identify which decisions changed.
3. Promotion requires explicit approval.
4. The previous baseline remains recoverable.
5. Promotion creates a new strategy version and audit record.
6. Experimental portfolio state is never copied into the primary portfolio.

# Epic 6 — Operational Quality and Research Reporting

## Issue 22. Introduce market-data quality gates

**Labels:** `epic:reliability`, `priority:P0`

**Description**

Strengthen the data pipeline to prevent unreliable market data from generating trades.

Validate:

- NIFTY 100 coverage.
- Missing sessions.
- Duplicate bars.
- Incorrect OHLC relationships.
- Invalid prices.
- Invalid volume.
- Stale data.
- Unexpected price movements.
- Corporate-action inconsistencies.
- Provider failures.

Distinguish exchange holidays from provider outages.

Data quality checks must run before new signals are converted into orders.

**Acceptance criteria**

1. Data completeness is measured per symbol.
2. Invalid data is recorded with explicit reasons.
3. Missing values are never silently replaced with zero prices.
4. Incomplete universe scans cannot be presented as complete.
5. Unsafe new orders are blocked.
6. Data source, adjustment mode and timestamp are recorded.

---

## Issue 23. Generate daily trading and research reports

**Labels:** `epic:reliability`, `priority:P1`

**Description**

Generate a daily report after every completed trading run.

Include:

### Market summary

- Trading date.
- Universe size.
- Data completeness.
- Qualified long signals.
- Qualified short signals.
- Rejected signals.

### Trading activity

- Pending orders.
- Executed orders.
- Rejected orders.
- New long positions.
- New short positions.
- Closed positions.

### Portfolio summary

- Starting equity.
- Ending equity.
- Cash.
- Long exposure.
- Short exposure.
- Realized P&L.
- Unrealized P&L.
- Daily return.
- Cumulative return.
- Transaction costs.

### Algorithm diagnostics

- Top patterns.
- Rejection reasons.
- Long/short signal distribution.
- Risk-limit rejections.
- Data-quality warnings.

### Operational status

- Run ID.
- Strategy version.
- Configuration hash.
- Data provider.
- Execution duration.
- Stage failures.

Persist reports by trading date.

**Acceptance criteria**

1. Every completed run produces a report.
2. Reports are available in Markdown and JSON.
3. Failed runs are explicitly marked.
4. Report generation cannot modify portfolio state.
5. Historical reports can be regenerated from persisted evidence.

---

## Issue 24. Implement portfolio replay and reconciliation

**Labels:** `epic:reliability`, `priority:P1`

**Description**

Implement a deterministic replay engine that reconstructs portfolio state from historical transactions.

Replay:

- Initial capital.
- Orders.
- Executions.
- Position openings.
- Position reductions and closures.
- Costs.
- Borrowing costs.
- Mark-to-market events.

Recalculate:

- Cash.
- Collateral.
- Position quantities.
- Realized P&L.
- Unrealized P&L.
- Equity.
- Exposure.

Compare reconstructed state against persisted portfolio snapshots.

Replay must be read-only and must never modify the original ledger.

**Acceptance criteria**

1. Portfolio state can be independently reconstructed.
2. Reconstructed balances match stored snapshots.
3. Discrepancies are reported with transaction references.
4. Replay works for long and short positions.
5. Original historical records remain unchanged.

---

## Issue 25. Implement continuous strategy health monitoring

**Labels:** `epic:reliability`, `priority:P2`

**Description**

Introduce recurring strategy-health evaluations.

Track rolling performance over:

- Last 20 trades.
- Last 50 trades.
- Last 100 trades.
- Last 30 sessions.
- Last 90 sessions.

Monitor:

- Declining expectancy.
- Increasing drawdown.
- Deteriorating win rate.
- Excessive trading frequency.
- Increasing transaction costs.
- Poor long/short performance balance.
- Pattern-specific deterioration.
- Regime-specific deterioration.

Generate warnings using configurable thresholds.

Do not automatically change strategy parameters, disable trading directions, or stop the primary paper portfolio in this initial release.

**Acceptance criteria**

1. Rolling metrics are calculated from persisted data.
2. Long and short health are evaluated independently.
3. Warnings include actual values and thresholds.
4. Small sample sizes are identified.
5. Evaluation history is persisted.
6. No automatic strategy modification occurs.

## **3. Dependency graph and implementation order**

I recommend this sequence. P0 issues establish the minimum trustworthy platform; P1 and P2 progressively add research sophistication.

## **Milestone 1 — Working research engine**

Foundation

Issues 1–8

**Deliverable:** CLI, NIFTY 100, ₹5 lakh portfolio, long/short simulation, persistent accounting and risk controls.

## **Milestone 2 — Automated trading**

Automation

Issues 9–12

**Deliverable:** Portfolio inspection, daily orchestrator, idempotency and scheduled EOD execution.

## **Milestone 3 — Performance visibility**

Analytics

Issues 13–15

**Deliverable:** Portfolio performance, strategy attribution and complete signal diagnostics.

## **Milestone 4 — Red-team laboratory**

Research

Issues 16–21

**Deliverable:** Isolated portfolios, parameter experiments, walk-forward validation, regime analysis and adversarial testing.

## **Milestone 5 — Research maturity**

Reliability

Issues 22–25

**Deliverable:** Data quality, daily reporting, portfolio replay and continuous health monitoring.

### **Critical dependency relationships**

\#chatgpt-mermaid-\_r_o6\_{font-family:-apple-system,"system-ui","Segoe UI",sans-serif;font-size:14px;fill:rgb(255, 255, 255);}@keyframes edge-animation-frame{from{stroke-dashoffset:0;}}@keyframes dash{to{stroke-dashoffset:0;}}#chatgpt-mermaid-\_r_o6\_ .edge-animation-slow{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 50s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_o6\_ .edge-animation-fast{stroke-dasharray:9,5!important;stroke-dashoffset:900;animation:dash 20s linear infinite;stroke-linecap:round;}#chatgpt-mermaid-\_r_o6\_ .error-icon{fill:rgba(255, 255, 255, 0.03137254901960784);}#chatgpt-mermaid-\_r_o6\_ .error-text{fill:rgb(255, 255, 255);stroke:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .edge-thickness-normal{stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .edge-thickness-thick{stroke-width:3.5px;}#chatgpt-mermaid-\_r_o6\_ .edge-pattern-solid{stroke-dasharray:0;}#chatgpt-mermaid-\_r_o6\_ .edge-thickness-invisible{stroke-width:0;fill:none;}#chatgpt-mermaid-\_r_o6\_ .edge-pattern-dashed{stroke-dasharray:3;}#chatgpt-mermaid-\_r_o6\_ .edge-pattern-dotted{stroke-dasharray:2;}#chatgpt-mermaid-\_r_o6\_ .marker{fill:rgba(255, 255, 255, 0.4980392156862745);stroke:rgba(255, 255, 255, 0.4980392156862745);}#chatgpt-mermaid-\_r_o6\_ .marker.cross{stroke:rgba(255, 255, 255, 0.4980392156862745);}#chatgpt-mermaid-\_r_o6\_ svg{font-family:-apple-system,"system-ui","Segoe UI",sans-serif;font-size:14px;}#chatgpt-mermaid-\_r_o6\_ p{margin:0;}#chatgpt-mermaid-\_r_o6\_ .label{font-family:-apple-system,"system-ui","Segoe UI",sans-serif;color:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .cluster-label text{fill:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .cluster-label span{color:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .cluster-label span p{background-color:transparent;}#chatgpt-mermaid-\_r_o6\_ .label text,#chatgpt-mermaid-\_r_o6\_ span{fill:rgb(255, 255, 255);color:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .node rect,#chatgpt-mermaid-\_r_o6\_ .node circle,#chatgpt-mermaid-\_r_o6\_ .node ellipse,#chatgpt-mermaid-\_r_o6\_ .node polygon,#chatgpt-mermaid-\_r_o6\_ .node path{fill:rgb(26, 40, 61);stroke:rgb(31, 78, 148);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .rough-node .label text,#chatgpt-mermaid-\_r_o6\_ .node .label text,#chatgpt-mermaid-\_r_o6\_ .image-shape .label,#chatgpt-mermaid-\_r_o6\_ .icon-shape .label{text-anchor:middle;}#chatgpt-mermaid-\_r_o6\_ .node .katex path{fill:#000;stroke:#000;stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .rough-node .label,#chatgpt-mermaid-\_r_o6\_ .node .label,#chatgpt-mermaid-\_r_o6\_ .image-shape .label,#chatgpt-mermaid-\_r_o6\_ .icon-shape .label{text-align:center;}#chatgpt-mermaid-\_r_o6\_ .node.clickable{cursor:pointer;}#chatgpt-mermaid-\_r_o6\_ .root .anchor path{fill:rgba(255, 255, 255, 0.4980392156862745)!important;stroke-width:0;stroke:rgba(255, 255, 255, 0.4980392156862745);}#chatgpt-mermaid-\_r_o6\_ .arrowheadPath{fill:rgba(255, 255, 255, 0.4980392156862745);}#chatgpt-mermaid-\_r_o6\_ .edgePath .path{stroke:rgba(255, 255, 255, 0.4980392156862745);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .flowchart-link{stroke:rgba(255, 255, 255, 0.4980392156862745);fill:none;}#chatgpt-mermaid-\_r_o6\_ .edgeLabel{background-color:rgba(24, 24, 24, 1);text-align:center;}#chatgpt-mermaid-\_r_o6\_ .edgeLabel p{background-color:rgba(24, 24, 24, 1);}#chatgpt-mermaid-\_r_o6\_ .edgeLabel rect{opacity:0.5;background-color:rgba(24, 24, 24, 1);fill:rgba(24, 24, 24, 1);}#chatgpt-mermaid-\_r_o6\_ .labelBkg{background-color:rgba(24, 24, 24, 0.5);}#chatgpt-mermaid-\_r_o6\_ .cluster rect{fill:rgba(255, 255, 255, 0.03137254901960784);stroke:rgba(255, 255, 255, 0.082);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .cluster text{fill:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ .cluster span{color:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ div.mermaidTooltip{position:absolute;text-align:center;max-width:200px;padding:2px;font-family:-apple-system,"system-ui","Segoe UI",sans-serif;font-size:12px;background:rgba(255, 255, 255, 0.03137254901960784);border:1px solid rgba(255, 255, 255, 0.082);border-radius:2px;pointer-events:none;z-index:100;}#chatgpt-mermaid-\_r_o6\_ .flowchartTitleText{text-anchor:middle;font-size:18px;fill:rgb(255, 255, 255);}#chatgpt-mermaid-\_r_o6\_ rect.text{fill:none;stroke-width:0;}#chatgpt-mermaid-\_r_o6\_ .icon-shape,#chatgpt-mermaid-\_r_o6\_ .image-shape{background-color:rgba(24, 24, 24, 1);text-align:center;}#chatgpt-mermaid-\_r_o6\_ .icon-shape p,#chatgpt-mermaid-\_r_o6\_ .image-shape p{background-color:rgba(24, 24, 24, 1);padding:2px;}#chatgpt-mermaid-\_r_o6\_ .icon-shape .label rect,#chatgpt-mermaid-\_r_o6\_ .image-shape .label rect{opacity:0.5;background-color:rgba(24, 24, 24, 1);fill:rgba(24, 24, 24, 1);}#chatgpt-mermaid-\_r_o6\_ .label-icon{display:inline-block;height:1em;overflow:visible;vertical-align:-0.125em;}#chatgpt-mermaid-\_r_o6\_ .node .label-icon path{fill:currentColor;stroke:revert;stroke-width:revert;}#chatgpt-mermaid-\_r_o6\_ .node .neo-node{stroke:rgb(31, 78, 148);}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node rect,#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].cluster rect,#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node polygon{stroke:url(#chatgpt-mermaid-\_r_o6\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].swimlane.cluster rect{filter:none;}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node path{stroke:url(#chatgpt-mermaid-\_r_o6\_-gradient);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node .outer-path{filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node .neo-line path{stroke:rgb(31, 78, 148);filter:none;}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node circle{stroke:url(#chatgpt-mermaid-\_r_o6\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].node circle .state-start{fill:#000000;}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].icon-shape .icon{fill:url(#chatgpt-mermaid-\_r_o6\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_o6\_ [data-look="neo"].icon-shape .icon-neo path{stroke:url(#chatgpt-mermaid-\_r_o6\_-gradient);filter:drop-shadow( 1px 2px 2px rgba(185,185,185,1));}#chatgpt-mermaid-\_r_o6\_ .node text{font-size:14px;font-weight:600;letter-spacing:normal;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_o6\_ .edgeLabels text{font-size:13px;font-weight:600;letter-spacing:-0.08px;fill:rgb(153, 206, 255);}#chatgpt-mermaid-\_r_o6\_ .node tspan[font-weight="normal"],#chatgpt-mermaid-\_r_o6\_ .edgeLabels tspan[font-weight="normal"]{font-weight:600;}#chatgpt-mermaid-\_r_o6\_ .edgeLabel .label rect{opacity:1;rx:13px;ry:13px;fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .node rect,#chatgpt-mermaid-\_r_o6\_ .node circle,#chatgpt-mermaid-\_r_o6\_ .node ellipse,#chatgpt-mermaid-\_r_o6\_ .node polygon,#chatgpt-mermaid-\_r_o6\_ .node path{fill:rgb(0, 40, 77);stroke:rgba(255, 255, 255, 0.1);stroke-width:1px;}#chatgpt-mermaid-\_r_o6\_ .node rect{rx:16px;ry:16px;}#chatgpt-mermaid-\_r_o6\_ .mermaid-decision .label-container{fill:rgb(0, 14, 26);stroke:rgb(26, 62, 95);stroke-dasharray:2,2;}#chatgpt-mermaid-\_r_o6\_ .edgePaths .flowchart-link{stroke:rgba(255, 255, 255, 0.498);stroke-width:1px;stroke-linecap:round;stroke-linejoin:round;}#chatgpt-mermaid-\_r_o6\_ .marker{fill:rgba(255, 255, 255, 0.498);stroke:rgba(255, 255, 255, 0.498);}#chatgpt-mermaid-\_r_o6\_ :root{--mermaid-font-family:-apple-system,"system-ui","Segoe UI",sans-serif;}CLI and configurationSQLite persistencePortfolio accountingLong/short executionRisk and position sizingPosition lifecycleDaily orchestratorIdempotencySchedulerPortfolio analyticsSignal diagnosticsIsolated experimentsWalk-forward validationStrategy comparisonStrategy health monitoring

## **4. Definition of done — project-wide engineering requirements**

I would attach these requirements to the overall project milestone rather than duplicate them in every issue.

| Area            | Requirement                                                 |
| --------------- | ----------------------------------------------------------- |
| Testing         | Unit, integration and regression tests                      |
| Determinism     | Identical data and configuration produce identical results  |
| Accounting      | Ledger reconciliation after every state transition          |
| Auditability    | Every signal, order, fill and exit is traceable             |
| Reproducibility | Every run records data, configuration and strategy versions |
| Safety          | No real brokerage integration                               |
| Reliability     | Safe retries and interrupted-run recovery                   |
| Research        | Experiments cannot mutate primary portfolio                 |
| Observability   | Structured logs and machine-readable reports                |

### **Important research constraints to make explicit**

There are four issues I would not compromise on:

1. **Survivorship bias:** NIFTY 100 membership changes over time. Historical backtests using today's constituents must be labelled accordingly. Eventually introduce point-in-time constituent history.
2. **Short-selling assumptions:** Synthetic short positions need collateral, mark-to-market liabilities, and configurable borrow costs. Zero borrowing cost is only a baseline assumption.
3. **Execution realism:** Daily OHLC data cannot always establish whether a stop or target was reached first. Use conservative fill assumptions and document them.
4. **No automatic optimization:** A strategy that performs best historically must not automatically become the active strategy. Require out-of-sample evidence and explicit approval.

## **5. Suggested GitHub milestones**

| Milestone                    | Issues | Exit condition                           |
| ---------------------------- | ------ | ---------------------------------------- |
| M1: Paper Trading Foundation | 1–8    | Correctly simulate long and short trades |
| M2: EOD Automation           | 9–12   | Reliable unattended daily execution      |
| M3: Performance Analytics    | 13–15  | Complete performance attribution         |
| M4: Red-Team Research        | 16–21  | Reproducible isolated experiments        |
| M5: Research Reliability     | 22–25  | Auditable, continuously evaluated system |

## **6. What I would build first**

My recommendation is to give your coding agent only Issues 1–5 initially.

Before moving to execution, insist on a working portfolio accounting test suite covering these scenarios:

- Start with ₹5,00,000.
- Open a long position.
- Open a short position.
- Mark both positions to market.
- Close the long at a profit.
- Close the short at a loss.
- Deduct costs.
- Verify cash, collateral, realized P&L and total equity.
- Restart the application and verify that the ledger is unchanged.

If those calculations aren't trustworthy, every subsequent performance metric will be misleading.

**The first major success criterion should be 30 consecutive trading sessions of unattended paper execution with zero accounting discrepancies and no duplicate orders.** That gives us a meaningful operational baseline before we start judging whether the strategy itself is good.

One final architectural recommendation: keep the primary portfolio as the control group and every experiment as an independent treatment group. This will make the research results substantially more useful when we eventually start comparing strategy changes.