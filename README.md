# Trading Analyst Agent (TAA)

A deterministic EOD swing-trading analysis engine with an LLM analyst on top.

Python computes every trade decision — entry, stop, target, position size, and qualification gates. The LLM (OpenAI) explains pre-computed evidence only; it never alters trade numbers.

## What it does

Given today's end-of-day market data for the NIFTY 100 universe, TAA answers:

> Are there any technically valid trades today, and if so, what are the exact parameters?

**NO TRADE** is a valid and expected outcome.

## Architecture

```
Market Data → Normalizer → TA Engine → Qualification Gates → Trade Plan → [Backtest | CLI]
```

Signal priority (from Zerodha Varsity TA methodology):

```
Pattern → Prior Trend → Volume → S/R → Dow Structure → R:R ≥ 1.5 → MACD/RSI (confirmatory)
```

## Source of truth

Rules are encoded from [Zerodha Varsity Module 2 — Technical Analysis](https://zerodha.com/varsity/). The canonical reference copy lives at `docs/TA.md` (symlink or copy from DigitalBrain).

## Project structure

```
├── PLAN.md              # Story-level execution plan
├── config/
│   ├── strategy.yaml    # Machine-readable strategy contract
│   └── nifty100.csv      # Universe constituents
├── data/                # Data loaders, normalizer, cache
├── patterns/            # Candlesticks, trend, S/R, Dow
├── indicators/          # RSI, MACD, moving averages
├── strategy/            # Scanner, qualification, risk
├── backtest/            # Historical validation (mandatory gate)
├── llm/                 # OpenAI analyst (explanation only)
├── models/              # Pydantic schemas
└── tests/
```

## CLI Commands

```
trading init                      Initialize local data directories
trading scan [--date YYYY-MM-DD]  Scan the universe for trade setups
  --verbose                       Show funnel report
trading analyze SYMBOL [--date]   Analyze a single symbol
trading paper status              Show paper-trading status
trading paper positions           List paper positions
  --direction LONG|SHORT          Filter by direction
  --status OPEN|CLOSED            Filter by status
trading paper refresh [--date]    Refresh open paper positions
trading backtest --start YYYY-MM-DD --end YYYY-MM-DD [--symbols A B ...] Run historical backtest
trading paper performance [--portfolio NAME] [--json] [--csv] [--historical] — Generate portfolio performance report with all metrics
trading config show               Print current strategy configuration
trading health                    Show system health
```

### Full command reference

- `trading init` — Create `data/cache/`, `data/cache/audits/`, `data/journal/` directories
- `trading scan [--date YYYY-MM-DD] [--verbose]` — Scan NIFTY 50 universe; shows candidates, qualified, rejected with funnel breakdown
- `trading analyze SYMBOL [--date YYYY-MM-DD]` — Single symbol analysis; decision, pattern, rejection reason
- `trading paper status` — Paper position overview: open count, closed count, manual entries
- `trading paper positions` — List open/closed positions; filter by `--direction` or `--status`
- `trading paper refresh [--date YYYY-MM-DD]` — Refresh all open positions using EOD data
- `trading backtest --start YYYY-MM-DD --end YYYY-MM-DD [--symbols ...]` — Historical backtest; saves equity curve and trades log
- `trading config show` — Full strategy.yaml configuration output
- `trading health` — System health check: config, journal, universe, strategy version

## Quick start

```bash
# Install uv: https://docs.astral.sh/uv/getting-started/installation/
uv sync --all-groups

# Run tests
uv run pytest

# Daily scan (--verbose shows why stocks were rejected)
uv run python -m strategy.scanner --date 2026-09-18 --verbose

# Backtest
uv run python -m backtest.run --start 2024-01-01 --end 2026-09-01

# Show current strategy configuration
uv run python -m cli.main config show

# Check system health
uv run python -m cli.main health --format json
```

### Using the CLI entry point

The Trading Analyst Agent is also available as a console script:

```bash
trading init
trading scan --date 2026-09-18 --verbose
trading config show
trading health
```

Family launcher (same Mac, no terminal)

Double-click **`scripts/Launch Trading Analyst.command`**. The first run may take a minute while dependencies install; after that it opens the app in your browser.

- Drag the `.command` file to the Desktop or Dock if you want a shortcut.
- Use **`scripts/Stop Trading Analyst.command`** to quit if the browser tab is closed but the app is still running.
- Put LLM settings in `.env` in the project folder once for AI explanations (optional; template fallback works without them):
  - `OPENAI_API_KEY` — API key for OpenAI or any OpenAI-compatible provider
  - `OPENAI_BASE_URL` — optional base URL (e.g. `http://localhost:11434/v1` for Ollama, or a proxy/gateway); alias: `OPENAI_API_BASE`
  - `OPENAI_MODEL` — optional model name (default `gpt-4o-mini`)

## Design principles

1. **Strategy validity ≠ empirical validity** — valid per methodology ≠ price prediction
2. **Quantified rules only** — no vague pattern detection
3. **Gated qualification** — mandatory gates first, confirmatory indicators last
4. **Backtest before live recommendations** — Milestone 5 blocks UI/LLM
5. **Pluggable data sources** — Yahoo/NSE/Kite behind `DataLoader` interface

## License

Private — personal trading research tool.