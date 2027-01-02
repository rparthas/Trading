# Architecture guide

This guide describes the paths visible in the current source tree. The console entry point is `trading = cli.main:main` in `pyproject.toml`; `cli/main.py` also supports `uv run python -m cli.main`.

## Implementation map

```mermaid
flowchart TD
    User[CLI user or launchd] --> CLI[cli/main.py]
    CLI --> Scan[strategy/scanner.py]
    CLI --> Daily[strategy/run_daily.py]
    CLI --> BT[backtest/engine.py]
    Daily --> Stages[strategy/stages/*]
    Scan --> Qualify[strategy/qualification.py and trade_plan.py]
    Stages --> Scan
    Stages --> Paper[paper and portfolio repositories]
    BT --> Scan
    Scan --> Loader[data/loader.py]
    Stages --> Loader
    Loader --> Adapter[data/adapters/yfinance_loader.py]
    Loader --> Cache[data/cache.py: Parquet]
    Paper --> DB[(data/db/trading.db)]
    Stages --> DB
    Scan --> Audit[data/cache/audits/*.json]
    Stages --> Report[(SQLite daily_reports)]
    Report -. optional --export-json .-> JSON[data/cache/daily_reports/*.json]
    BT --> BTOut[backtest/output/* via backtest.run.py]
    Plan[TradePlan] -. optional explanation call .-> LLM[llm/analyst.py]
```

## Main execution paths

### Scan and analyze

`trading scan` dispatches from `cli/main.py` to `strategy.scanner.scan_universe`. The scanner loads the configured universe, loads normalized OHLCV through `data.loader`, qualifies each symbol, and builds a deterministic trade plan for qualified signals. The core scan writes `data/cache/audits/scan_YYYY-MM-DD.json`. `trading analyze SYMBOL` follows the same per-symbol analysis path without scanning the whole universe.

`config/strategy.yaml` currently declares `universe.type: nifty100` and `universe.symbols_source: config/nifty100.csv`; `data.universe` reads that CSV. This is the configured universe source. The CLI does not hard-code a NIFTY 50 scan.

### Daily run

`trading run-daily [--date YYYY-MM-DD] [--force] [--export-json]` dispatches to `DailyTradingOrchestrator` in `strategy/run_daily.py`. Each report is durably stored in SQLite by run ID with its session date, generation time, strategy version, and full summary JSON. `--export-json` additionally writes the current session report under `data/cache/daily_reports/`; normal and scheduled runs are database only. Its ordered stages are:

1. Determine the latest NSE session.
2. Fetch missing market data.
3. Validate the universe and available data.
4. Evaluate pending orders and fill due orders.
5. Refresh existing positions.
6. Evaluate new positions.
7. Scan the validated NIFTY 100 universe.
8. Generate candidates from scan results.
9. Apply portfolio risk constraints.
10. Create pending paper orders for the next session open.
11. Persist scan decisions and configuration/version evidence.
12. Calculate portfolio equity using the shared live mark-to-market valuation and upsert one `daily_equity` record for each complete portfolio/session (reruns update the same portfolio/date rather than duplicating it; old history is not backfilled). The persisted `equity_date` is the requested session date, while price marks are taken from the latest cached close at or before that date and may therefore be from an earlier day. Portfolios with incomplete or stale marks, malformed position entry prices/share quantities, malformed closed-position realized P&L, or failed position queries never persist `daily_equity`, rather than recording stale ledger-snapshot equity. Such portfolios are listed in the stage result under `skipped_daily_equity` with `status: skipped_incomplete` (incomplete/stale/invalid marks; per-portfolio `total_equity` and any unavailable position-derived values are `None`, `valuation_status: incomplete`, and `valuation_error` carries the missing/invalid reason) or `status: skipped_position_query_error` (the portfolio is returned with `valuation_status: position_query_error`, `valuation_error`, null position-derived metrics rather than zero positions, and `missing_prices` containing the query failure reason). Whenever any portfolio is incomplete, the overall stage `total_equity` is `None` and `valuation_complete` is false (other overall sums are computed from the available per-portfolio values); when any portfolio has a position-query error, every overall aggregate field (`total_cash`, `long_market_value`, `short_market_value`, `total_equity`, `realized_pnl`, `unrealized_pnl`, `transaction_costs`, `gross_exposure`, `net_exposure`) is `None` with overall `valuation_status: position_query_error` and `valuation_complete: false`.
13. Write the daily JSON report.

The orchestrator records stage state and uses a database lock/idempotency checks to avoid repeating completed work unless forced. `trading scheduler install` uses macOS launchd and points it at `scheduler run-now`.

**Static-inspection finding (runtime behavior not confirmed):** `scripts/scheduler_launchd.py:run_now()` launches `cli/main.py scheduler run-now` again. The scheduler command handler routes `run-now` back to `run_now()`, so source inspection shows a recursive subprocess path instead of a call to `run-daily`. This is a code-path finding only; no scheduler command was run to confirm runtime behavior.

### Backtesting

The backtest is a historical research tool for seeing how the configured scan and trade-plan rules would have behaved on daily OHLCV bars. It helps inspect candidate timing, trade outcomes, and a simple realized-equity series. It is a deterministic bar-based simulation, not a replay of live orders or a forecast of future returns.

#### What it simulates

For each date in the requested interval, `backtest.engine.run_backtest` first checks open positions against that date's bar. It then calls `strategy.scanner.analyze_stock` for eligible symbols using data no later than the scan date. That path runs `strategy.qualification.qualify_trade` and `strategy.trade_plan.build_trade_plan`, including configured pattern detection, qualification gates, target construction, and position sizing. A qualified signal is recorded for that scan date and entered at the next available trading date in the combined loaded data, using that symbol's daily `open` as the fill price. The plan's stop, target, and share count are carried into the simulated position.

On each later available bar, `strategy.exit_rules.check_bar_exit` applies these rules:

- A maximum holding date exits at that bar's `close`. The date is calculated as entry date plus the configured maximum holding value in **calendar days**, even though the code variable is named `max_holding`.
- Otherwise, a long exits at its stop if the bar's low touches or crosses it, or at its target if the high touches or crosses it. A short uses the inverse high/low checks. If both stop and target are touched in one daily bar, the stop wins because it is checked first.
- Positions still open at the end of the requested trading dates are closed at the last available close on or before the end date, with reason `end_of_backtest`.

Entry uses the next bar's open, but stop/target fills use the exact configured level after an intraday touch; the simulation does not model gaps through those levels. P&L is the directional price change multiplied by shares. Equity is updated when positions close; the recorded equity curve does not mark open positions to market each day.

#### Universe, data, and relationship to other workflows

By default, `trading backtest` uses the configured universe from `config/nifty100.csv`; `--symbols` replaces it with the supplied symbols. The engine preloads each symbol through the end date, starting at a calendar-month lookback before the requested start (one month more than `timeframe.lookback_months`), then uses the union of dates present in the loaded data frames as simulation dates. A symbol without a bar on a simulation date is skipped for that day's position check. The active loader normalizes OHLCV and uses the configured `yfinance` provider, `.NS` suffix, and Parquet cache under `data/cache/`.

The signal and trade-plan logic is shared with scan/analyze, including qualification gates. The backtest does not call `scan_universe`, write scan audit files, run the daily orchestrator's staged workflow, process pending paper orders, update the SQLite portfolio, or invoke the optional LLM module. It also does not apply daily portfolio risk constraints as orders; its own portfolio constraint is the configured `risk.max_open_positions`, with each position's shares coming from the trade plan. It skips a symbol that already has a simulated open position.

#### Results and limitations

The normal CLI text summary reports initial capital, final equity, trade count, win rate, profit factor, expectancy, maximum drawdown, Sharpe ratio, and average holding days. `--format json` returns the serialized trades, equity-curve dates and values, and initial capital. Each trade includes symbol, direction, pattern, signal/entry/exit dates, prices, stop, target, shares, P&L, P&L percent, exit reason, holding days, and pattern observation ID. The metrics are in `backtest/metrics.py`; for example, Sharpe uses daily percentage changes of the recorded equity series and 252 periods per year.

This is an idealized daily-bar model. There are no brokerage fees, taxes, slippage, liquidity/partial-fill constraints, or explicit market impact. A touched stop/target is filled at its level even if the open gapped past it, and ambiguous same-day stop/target touches resolve to the stop. The supplied symbols are whatever the current universe file contains, not a date-specific historical membership snapshot, so survivorship and symbol-history effects can matter. Data loading exceptions are skipped per symbol, and missing bars can postpone exit checks or leave gaps in the common simulation calendar. The equity curve records realized P&L, not daily mark-to-market, and it has an additional end-of-run limitation: the engine closes remaining positions and adds their trades after recording the final equity point. Those `end_of_backtest` exits therefore appear in the trade list and trade-based metrics, but their P&L is absent from the equity curve and displayed final equity; curve-based maximum drawdown and Sharpe also exclude it. Do not read “realized-only” as meaning every closed trade is reflected in equity.

Run from the project root:

```bash
trading backtest --start 2023-01-01 --end 2023-12-31
trading backtest --start 2023-01-01 --end 2023-12-31 --symbols RELIANCE TCS --format json
```

`--start` and `--end` are required ISO dates; `--symbols` and `--format text|json` are optional. This CLI prints a summary or JSON and does not save report files. The separate `python -m backtest.run` entry point accepts `--start`, `--end`, and optional `--symbols`, prints the summary, and writes `backtest/output/trades.csv` plus `backtest/output/equity_curve.png`.
There is no source-enforced “backtest before live recommendations” gate in the CLI path. The daily paper workflow can be invoked independently. The LLM module is also not wired into scan, daily, or backtest execution.

## Data, configuration, and persistence

- **Acquisition:** `data.loader.get_loader()` reads `data.provider` from `config/strategy.yaml`. Its implemented provider branch is `yfinance`, using `data/adapters/yfinance_loader.py` and the `.NS` suffix. Unknown providers raise an error. `data/normalizer.py` standardizes OHLCV data.
- **Cache:** `data/cache.py` stores per-symbol Parquet data and metadata under the configured `data.cache_dir`, currently `data/cache/`. The cached loader reads covered ranges and fetches/merges missing or stale data.
- **Strategy boundary:** YAML in `config/strategy.yaml` supplies the legacy full strategy dictionary used by scan, daily, and backtest paths. `config/settings.yaml`, Pydantic models in `config/models.py`, and `config/settings.py` provide the typed application settings path. Do not infer provider pluggability from the broader `Literal` type alone: the active `data.loader` factory currently implements only `yfinance`.
- **Universe boundary:** `config/nifty100.csv` is the current strategy-configured symbol list, with `config/nifty100.meta.yaml` metadata. `config/nifty50.csv` exists as a separate file but is not the active `strategy.yaml` source.
- **SQLite:** `data/db.py` sets the database path to `data/db/trading.db`. Repositories persist portfolios, positions, orders, transactions, paper journal entries, audit records, daily run state, daily reports, and related analytics data there.
- **Other outputs:** scan audit JSON is under `data/cache/audits/`; daily report JSON is an opt-in export under `data/cache/daily_reports/`; the legacy JSON journal cache is `data/journal/trades.json` and SQLite is authoritative for the journal; standalone backtest reports go under `backtest/output/`.

## Paper flows

The daily workflow evaluates existing pending orders and positions before scanning for new candidates. Candidates pass through risk constraints, then `generate_paper_orders` creates idempotent pending SQLite orders targeting the next session open (the helper skips weekends; holiday resolution is separate). A later daily run evaluates/fills due orders and updates positions and equity.

The CLI exposes two related interfaces: `paper status|positions|refresh` covers the journal and legacy position refresh path; `paper orders|trades|portfolio|positions-db` reads the SQLite-backed portfolio model. The daily orchestrator loads the journal at startup and reconciles its SQLite-backed snapshot on exit.

`paper portfolio` and the current `performance` report share `data/valuation.py:calculate_live_mark_to_market` for live open-position marks, realized/unrealized P&L, and current capital/equity, including short handling and incomplete/stale-mark behavior. Live marks use the latest available close on or before the requested date (normally the latest cached close); they are not necessarily same-day live quotes. When the equity stage requests a session date, `daily_equity.equity_date` records that requested session date even if the price marks used resolve to an earlier cached close at or before it. Malformed open-position entry prices or share quantities (null, non-numeric, non-finite, fractional, zero, or negative shares) and malformed closed-position realized P&L values are reported as incomplete valuation reasons instead of raising or silently computing wrong P&L. Per-position monetary values are rounded to cents before aggregation so displayed position rows add up to reported realized/unrealized P&L and current capital totals; the underlying per-position mark-to-market formula is unchanged. In the current performance view, total equity, realized P&L, and unrealized P&L are live; cash, long/short market values, transaction/borrowing costs, and exposures are still loaded from the latest stored portfolio snapshot and are labeled as stored-snapshot values in text output and via `ledger_values_source: stored_snapshot` plus `ledger_snapshot_date` and `ledger_total_equity` in JSON/CSV. Stored-snapshot ledger values and live valuation use different P&L bases, so the report does not claim they reconcile or match; only the stored snapshot's internal accounting reconciliation remains in `PortfolioPerformanceCalculator.reconcile()`. `performance` reporting reads SQLite in read-only mode via `get_readonly_db()` (SQLite read-only when no process-wide database is already open), does not call schema initialization, migrate schema, create a missing database file, create missing portfolios, or write baseline snapshots. A missing database is reported distinctly from a missing portfolio (`valuation_status: missing_database` versus `missing_portfolio`, with `valuation_error` in API JSON/CSV and clear CLI errors/statuses). Failed position queries are surfaced as `valuation_status: position_query_error` / incomplete with no zero-filled P&L or daily-equity persistence. `paper portfolio` uses the same read-only SQLite pattern for its reads. SQLite read-only is the scope; the market-data loader used for marks is unchanged, so a cache miss or stale cached range can still trigger configured-provider network reads and normal parquet/metadata cache writes (and cache-corruption quarantine renames) under `data/cache/`. `performance --historical` reads only recorded `daily_equity` rows; if none exist, text output says so explicitly, JSON uses `historical_status: empty` with `null` historical metrics/empty curves rather than misleading zeros, and CSV uses `historical_status,empty` with blank historical metric values rather than fabricated history.

## LLM boundary

`llm/analyst.py` accepts an already-created `TradePlan`, calls an OpenAI-compatible chat endpoint only when `OPENAI_API_KEY` is present, and falls back to a template when no client is available. It checks generated numeric values against the plan and returns the template if the output contains unsupported numbers. Current source search shows no caller from the CLI, scanner, daily workflow, or backtest; treat it as an optional standalone module rather than an active analysis stage. Configuration names are `OPENAI_API_KEY`, `OPENAI_BASE_URL` (alias `OPENAI_API_BASE`), and `OPENAI_MODEL`.

## CLI surface

Top-level commands registered in `cli/main.py` are `init`, `scan`, `analyze`, `paper`, `backtest`, `config`, `health`, `run-daily`, `performance`, `strategy-performance`, `scheduler`, `experiment`, `regime`, and `diagnostics`. Subcommands are listed in the README; use `trading --help` for the live parser options.
