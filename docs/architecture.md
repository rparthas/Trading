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
12. Calculate portfolio equity.
13. Write the daily JSON report.

The orchestrator records stage state and uses a database lock/idempotency checks to avoid repeating completed work unless forced. `trading scheduler install` uses macOS launchd and points it at `scheduler run-now`.

**Static-inspection finding (runtime behavior not confirmed):** `scripts/scheduler_launchd.py:run_now()` launches `cli/main.py scheduler run-now` again. The scheduler command handler routes `run-now` back to `run_now()`, so source inspection shows a recursive subprocess path instead of a call to `run-daily`. This is a code-path finding only; no scheduler command was run to confirm runtime behavior.

### Backtest

`trading backtest --start ... --end ... [--symbols ...]` calls `backtest.engine.run_backtest` with the YAML strategy config and the same `data.loader.load_ohlcv` path. The engine walks dates, evaluates signals using the scanner/qualification path, and simulates entries and exits. The CLI prints text or JSON; the separate `python -m backtest.run` entry point also calls `backtest.reports.save_report`, writing `backtest/output/trades.csv` and `backtest/output/equity_curve.png`.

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

## LLM boundary

`llm/analyst.py` accepts an already-created `TradePlan`, calls an OpenAI-compatible chat endpoint only when `OPENAI_API_KEY` is present, and falls back to a template when no client is available. It checks generated numeric values against the plan and returns the template if the output contains unsupported numbers. Current source search shows no caller from the CLI, scanner, daily workflow, or backtest; treat it as an optional standalone module rather than an active analysis stage. Configuration names are `OPENAI_API_KEY`, `OPENAI_BASE_URL` (alias `OPENAI_API_BASE`), and `OPENAI_MODEL`.

## CLI surface

Top-level commands registered in `cli/main.py` are `init`, `scan`, `analyze`, `paper`, `backtest`, `config`, `health`, `run-daily`, `performance`, `strategy-performance`, `scheduler`, `experiment`, `regime`, and `diagnostics`. Subcommands are listed in the README; use `trading --help` for the live parser options.
