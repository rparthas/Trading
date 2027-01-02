# Trading Analyst Agent

A Python application for end-of-day market scans, paper portfolio workflows, and historical backtests. The configured market data path uses Yahoo Finance through `yfinance`; the current code does not provide interchangeable Yahoo, NSE, and Kite adapters.

## Start here

Install dependencies with `uv sync --all-groups`, then use the `trading` console command (registered in `pyproject.toml`) or `uv run python -m cli.main`.

```bash
trading scan --date YYYY-MM-DD --verbose
trading analyze SYMBOL --date YYYY-MM-DD
trading run-daily --date YYYY-MM-DD [--export-json]
trading backtest --start YYYY-MM-DD --end YYYY-MM-DD [--symbols SYMBOL ...]
trading config show [--format text|yaml|json]
trading health
```

`trading run-daily` executes the staged EOD workflow and stores its full daily report in SQLite. Add `--export-json` to also write the report under `data/cache/daily_reports/`. Its equity stage records one idempotent `daily_equity` point per portfolio/session using the same live valuation as `trading paper portfolio` and the current `trading performance` view. The persisted `daily_equity.equity_date` is the requested session date, while live price marks use the latest cached close at or before that date (normally the most recent cached close, which may be earlier than the session date). Portfolios with incomplete/stale/invalid marks or failed position queries are skipped (no `daily_equity` write); any incomplete portfolio makes the overall stage `total_equity` null, and a position-query error marks that portfolio `valuation_status: position_query_error` with null metrics and makes all overall aggregate fields null. `paper portfolio` and `performance` read SQLite read-only and do not create/migrate the database; the market-data loader may still fetch from its configured provider and write parquet/metadata cache files under `data/cache/` on a cache miss or stale range. See [the architecture guide](docs/architecture.md) for stage order, storage paths, paper flows, and scheduler details. Backtests reuse the scanner and qualification rules, then simulate next-session-open entries with daily-bar exits; they are useful for historical strategy research and do not model execution costs. See the [Backtesting section](docs/architecture.md#backtesting) for assumptions, caveats, outputs, and CLI examples.

## CLI commands

- `init`
- `scan`, `analyze`
- `paper status|positions|refresh|orders|trades|portfolio|positions-db`
- `backtest`
- `config show`, `health`, `run-daily`
- `performance` (current live mark-to-market view; `--historical` uses recorded `daily_equity` history), `strategy-performance`
- `scheduler install|status|uninstall|run-now`
- `experiment create|list|run|status|report|compare`
- `regime classify`
- `diagnostics daily|symbol|rejections|signals`

Run `trading --help` and `trading <command> --help` for the current arguments. The CLI is implemented in `cli/main.py`.

## Configuration and data

Strategy and data settings are loaded from `config/strategy.yaml`; universe symbols are loaded from the CSV selected by that configuration (currently `config/nifty100.csv`), with metadata in `config/nifty100.meta.yaml`. `trading config show` prints the merged strategy configuration as indented, readable YAML by default; `--format text` and `--format yaml` both select that YAML view, while `--format json` prints the same configuration as machine-readable JSON. The loader normalizes OHLCV and caches it as per-symbol Parquet files under `data/cache/`. SQLite state, including portfolios, orders, run state, and the authoritative paper journal, lives in `data/db/trading.db`.

The optional explanation module in `llm/` can describe an already-built trade plan. It is not part of the scanner, daily workflow, or backtest execution path, and it does not define trade numbers. `OPENAI_API_KEY`, `OPENAI_BASE_URL` (or `OPENAI_API_BASE`), and `OPENAI_MODEL` are read by that module when called.

## Project layout

```text
cli/                 Command line entry point
strategy/            Scanner, qualification, risk, daily orchestrator and stages
backtest/            Historical simulation and reports
data/                Market data, cache, SQLite repositories and analytics
data/adapters/       Configured Yahoo Finance adapter
config/              Strategy, application settings and universe configuration
patterns/ indicators/ Pattern detection and technical indicators
paper/               Paper journal, execution and position helpers
llm/ models/         Optional trade-plan explanation and domain models
scripts/             macOS launchd scheduler integration
docs/                Architecture and research notes
tests/               Automated tests
```

This repository is a private personal trading research tool.
