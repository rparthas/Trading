This file is a merged representation of the entire codebase, combined into a single document by Repomix.

# File Summary

## Purpose
This file contains a packed representation of the entire repository's contents.
It is designed to be easily consumable by AI systems for analysis, code review,
or other automated processes.

## File Format
The content is organized as follows:
1. This summary section
2. Repository information
3. Directory structure
4. Repository files (if enabled)
5. Multiple file entries, each consisting of:
  a. A header with the file path (## File: path/to/file)
  b. The full contents of the file in a code block

## Usage Guidelines
- This file should be treated as read-only. Any changes should be made to the
  original repository files, not this packed version.
- When processing this file, use the file path to distinguish
  between different files in the repository.
- Be aware that this file may contain sensitive information. Handle it with
  the same level of security as you would the original repository.

## Notes
- Some files may have been excluded based on .gitignore rules and Repomix's configuration
- Binary files are not included in this packed representation. Please refer to the Repository Structure section for a complete list of file paths, including binary files
- Files matching patterns in .gitignore are excluded
- Files matching default ignore patterns are excluded
- Files are sorted by Git change count (files with more changes are at the bottom)

# Directory Structure
````
backtest/
  __init__.py
  engine.py
  metrics.py
  reports.py
  run.py
config/
  __init__.py
  nifty50.csv
  strategy.yaml
data/
  adapters/
    __init__.py
    yfinance_loader.py
  __init__.py
  cache.py
  loader.py
  normalizer.py
docs/
  adr/
    0001-mobile-engine-execution.md
  mobile-migration-baseline.md
  TA-reference.md
indicators/
  __init__.py
  macd.py
  moving_average.py
  rsi.py
llm/
  __init__.py
  analyst.py
  prompts.py
models/
  __init__.py
  market.py
  trade.py
pages/
  1_Dashboard.py
  2_Scanner.py
  3_Stock_Analysis.py
  4_Backtest.py
  5_Journal.py
paper/
  __init__.py
  positions.py
patterns/
  __init__.py
  candle_utils.py
  detect.py
  dow.py
  multi_candle.py
  single_candle.py
  support_resistance.py
  trend.py
  volume.py
scripts/
  Launch Trading Analyst.command
  Stop Trading Analyst.command
strategy/
  __init__.py
  diagnostics.py
  exit_rules.py
  position_sizing.py
  qualification.py
  risk.py
  scanner.py
  trade_plan.py
tests/
  __init__.py
  test_backtest.py
  test_data.py
  test_models.py
  test_paper.py
  test_patterns.py
  test_strategy_config.py
  test_strategy.py
  tests_llm.py
ui/
  __init__.py
  display.py
  journal.py
  paper_actions.py
.gitignore
app.py
conftest.py
MOBILE_APP_SPEC.md
PLAN.md
pyproject.toml
README.md
````

# Files

## File: docs/adr/0001-mobile-engine-execution.md
````markdown
# ADR 0001: Mobile engine execution model

**Status:** Accepted (pending owner confirmation on hosting — see [O1](../mobile-migration-baseline.md#8-open-unknowns-and-owner-decisions))  
**Date:** 2026-11-16  
**Context:** [MOBILE_APP_SPEC.md](../../MOBILE_APP_SPEC.md) §3.2, Phase 0 baseline

---

## Context

The Trading Analyst Agent (TAA) engine is implemented in **Python 3.11+** with:

- Scientific stack: **pandas**, **numpy**, **pyarrow**
- Native dependency: **TA-Lib**
- Market data: **yfinance** with on-disk **parquet** cache
- Presentation today: **Streamlit** (desktop-oriented server UI)

The mobile target is **Tauri 2** with **React + TypeScript** on Android first, iOS second. Tauri 2 officially supports mobile (`tauri android init`, `tauri ios init`) and local **SQLite** via `tauri-plugin-sql`, but it does **not** provide a supported path to embed the full existing Python scientific stack on device.

Phase 0 tests: **38/38 passing** with no API layer present.

---

## Decision

Adopt an **API-backed Python engine** for the first mobile release:

1. Keep the current Python packages as the **authoritative** implementation of scans, qualification, backtests, market-data normalization, and (optionally) LLM explanation with existing guardrails.
2. Add a **versioned HTTPS API** (OpenAPI-described) that the Tauri app calls for compute and fresh market data.
3. Store **journal entries**, **scan/analysis/backtest read models**, **settings**, and **audit events** in **on-device SQLite** (application-private storage).
4. Treat cached scan/analysis results as **read-only offline** displays; do not claim offline **fresh** scans or backtests while the engine remains remote.
5. Use **configurable base URL** (local dev default, production URL set in Settings) — no secrets in the mobile binary; LLM keys remain on the server when possible.

**Rejected for MVP (deferred):**

- **Bundled Python on mobile** (e.g. Chaquopy, custom embedded interpreter) — high risk with TA-Lib/pandas/pyarrow across Android/iOS, weak parity story.
- **Full Rust rewrite of strategy engine** — correct long-term option for offline scans, but disproportionate scope before Android MVP.
- **Streamlit in WebView** — wrong UX model, no offline journal/SQLite integration, desktop path assumptions.

---

## Consequences

### Positive

- Preserves deterministic engine behavior and existing tests with minimal core changes.
- Streamlit can remain operational during Phase 1–3 by sharing libraries with the API.
- Clear parity gate: API responses must match direct Python calls (`MOBILE_APP_SPEC` §11.5).
- Tauri mobile scope stays focused: UI, navigation, SQLite, networking, secure storage for optional user settings.

### Negative

- **Network dependency** for new scans, analysis, backtests, paper position refresh (unless bars are pre-fetched), and LLM calls.
- Requires **private deployment** discipline for the API (not a public multi-tenant product per spec).
- Latency and availability become user-visible (offline/error states required in every screen).

### Implementation notes

| Concern | Approach |
|---------|----------|
| Paper trading exits | Expose API for EOD refresh/close using `paper/positions.py` logic — **do not reimplement** exit rules in TypeScript |
| Journal | Local SQLite is source of truth for manual entries; sync paper state carefully with API responses |
| Contracts | Pydantic models in `models/trade.py` + OpenAPI → generated/shared TS types |
| Dev API | Local process (e.g. `uvicorn` on loopback/LAN); production URL via Settings |
| Security | HTTPS in production, strict Tauri CSP/capabilities, no API keys in SQLite |

---

## Alternatives considered

| Alternative | Why not for MVP |
|-------------|-----------------|
| On-device Python runtime | Uncertain TA-Lib wheels, large binary, iOS restrictions, long validation cycle |
| Rust port of engine | High effort; loses direct reuse of 38 tests and Streamlit parity until full port |
| Hybrid: cache-only mobile app | Cannot open/refresh paper trades or run backtests without compute path |

---

## Compliance with spec

Aligns with `MOBILE_APP_SPEC.md` §3.2 recommended approach and Phase 1 deliverables (local dev API, OpenAPI, contract tests).

**Owner action required:** Confirm **O1** (hosting model) and whether **O2** (mandatory offline scans) overrides this ADR. If offline scans are mandatory, stop Phase 1 API work and produce a Rust-port / mobile-Python estimate before proceeding.
````

## File: docs/mobile-migration-baseline.md
````markdown
# Mobile migration baseline (Phase 0)

**Date:** 2026-11-16  
**Spec:** [MOBILE_APP_SPEC.md](../MOBILE_APP_SPEC.md)  
**Scope:** Repository reconnaissance only — no business-logic changes in this phase.

---

## 1. Repository inventory

### 1.1 Layout vs. spec suggestion

The spec suggests a `backend/` tree plus `src/`, `src-tauri/`, and `contracts/`. The working repo keeps the Python engine at the **repository root** (no `backend/` yet, no Tauri project, no OpenAPI contract).

| Spec area | Actual path |
|-----------|-------------|
| App shell | `app.py` — Streamlit `st.navigation` over five pages |
| Dashboard | `pages/1_Dashboard.py` |
| Scanner | `pages/2_Scanner.py` |
| Stock analysis | `pages/3_Stock_Analysis.py` |
| Backtest | `pages/4_Backtest.py` |
| Journal | `pages/5_Journal.py` |
| Strategy config | `config/strategy.yaml`, `config/nifty50.csv` |
| Config loaders | `config/__init__.py` — `load_strategy()`, `load_universe()` |
| Models | `models/trade.py`, `models/market.py` |
| Engine | `strategy/`, `patterns/`, `indicators/`, `data/`, `backtest/` |
| Paper trading | `paper/positions.py`, `ui/paper_actions.py` |
| Journal storage | `ui/journal.py` → `data/journal/trades.json` |
| LLM | `llm/analyst.py`, `llm/prompts.py` |
| Tests | `tests/` (8 modules, 38 tests) |
| Docs | `docs/TA-reference.md` only (before this phase) |

**Phase 1 mapping decision (recommended):** Add `backend/api/` (or `api/`) as a thin FastAPI (or similar) layer **without** moving existing packages initially; optionally relocate Python packages under `backend/` later if desired.

### 1.2 Runtime and dependencies

- **Package manager:** `uv` (`pyproject.toml`, `uv.lock`)
- **Python:** `requires-python >= 3.11`; local run used **CPython 3.13.15** (`.venv` was recreated because it pointed at a missing 3.14 interpreter)
- **Key deps:** pandas, numpy, pydantic, PyYAML, yfinance, pyarrow, **ta-lib** (native), streamlit, plotly, openai, matplotlib
- **Not present:** HTTP API framework, Tauri, React, SQLite mobile layer, OpenAPI artifacts

### 1.3 Data and persistence

| Asset | Location | Notes |
|-------|----------|--------|
| OHLCV cache | `data/cache/*.parquet` + `*.meta.json` | Per-symbol parquet on disk |
| Scan audits | `data/cache/audits/` | Example JSON snapshots |
| Journal | `data/journal/trades.json` | **File does not exist in repo yet** (path created on first save) |
| Backtest reports | `backtest/reports.py` → `OUTPUT_DIR` | Used by Streamlit backtest page |
| Secrets | `.env` (gitignored) | `OPENAI_API_KEY`, optional `OPENAI_BASE_URL`, `OPENAI_MODEL` |

---

## 2. Streamlit behavior summary

### 2.1 Navigation

Five primary destinations via `app.py`: Dashboard, Scanner, Stock analysis, Backtest, Journal. Settings are **not** a separate page (mobile spec adds Settings elsewhere).

### 2.2 Dashboard (`pages/1_Dashboard.py`)

- Explicit **market status not connected** (`st.info`).
- Strategy version and universe from `load_strategy()`.
- Scan uses `date.today()` with `@st.cache_data` → `scan_universe(today)`.
- Shows candidate / qualified / rejected / no-pattern counts; qualified table via `ui.display.scan_result_rows`.
- Rejection aggregation by `failed_gate` in expander.
- Refresh clears scan cache.

### 2.3 Scanner (`pages/2_Scanner.py`)

- Date picker: today back **3 years**.
- Filter: All, TRADE, REJECTED, NO_PATTERN (presentation only).
- Cached `scan_universe(scan_date)`.
- Paper trade buttons on qualified rows (`ui.paper_actions.paper_trade_button`).

### 2.4 Stock analysis (`pages/3_Stock_Analysis.py`)

- Universe select from `load_universe()`; date bounds same as scanner.
- `analyze_stock(symbol, scan_date)` cached.
- Gate checklist, trade plan table, optional **Explain trade** via `llm.analyst.explain_trade`.
- Paper trade when `trade_plan` present.
- `st.session_state["analysis_symbol"]` for symbol persistence (no cross-page deep link from scanner in current code).

### 2.5 Backtest (`pages/4_Backtest.py`)

- Default range ~2 years to today; validates start ≤ end.
- `run_backtest(symbols, start, end, cfg)` + `summarize` + equity/trade display + `save_report`.

### 2.6 Journal (`pages/5_Journal.py`) — **manual entry contract**

**Paper section**

- Refresh calls `refresh_paper_entries(load_journal())` (EOD bars, stop/target/max-holding via `paper/positions.py` + `strategy/exit_rules.py`).
- Metrics: open count, closed count, realized P&L (closed paper), unrealized P&L (open paper).
- Manual close: select open position, exit price (defaults to entry), reason fixed `"manual"` in UI.

**Manual section** (expander “Manual log (optional)”)

| Field | Control | Stored keys |
|-------|---------|-------------|
| Symbol | text | `symbol` (uppercased) |
| Trade date | date | `trade_date` ISO |
| Direction | LONG / SHORT | `direction` |
| Entry, stop, target | number | `entry`, `stop`, `target` |
| Shares | int ≥ 1 | `shares` |
| Outcome | Open, Win, Loss, Breakeven | `outcome` |
| Notes | textarea | `notes` |
| — | — | `type`: `"manual"` (set in page, not in `add_journal_entry`) |
| — | — | `created_at` via `add_journal_entry` if missing |

Manual entries **do not** set `id`, `status`, or paper-specific fields; they are listed separately via `split_journal_entries` (anything with `type != "paper"` is manual).

**Destructive action:** “Clear entire journal” writes `[]` to JSON.

**Paper open** (`open_paper_from_plan` in `paper/positions.py`):

- Enforces `max_open_positions` (default **5** from strategy.yaml) and **one open paper position per symbol**.
- Persists full paper schema: `id`, `type`, `status`, symbol, dates, prices, pattern metadata, `max_holding_days`, notes, timestamps, etc.

---

## 3. Strategy and config defaults

From `config/strategy.yaml` (version **1.0.0**):

| Area | Default |
|------|---------|
| Data provider | `yfinance`, suffix `.NS`, cache `data/cache` |
| Universe | `nifty50` from `config/nifty50.csv` |
| Timeframe | 1d; lookback 12m; S/R 24m; holding **3–10** days |
| R:R minimum | **1.5** |
| Volume ratio | ≥ **1.0** vs 10-day average |
| Account size | **1,000,000** INR |
| Max risk per trade | **0.5%** |
| Max position | **10%** |
| Max open positions | **5** |
| Indicator confirmation size multiplier | **1.25** |

Gates: mandatory (pattern, prior trend, volume, S/R, stop/SR alignment, R:R) + confirmatory (Dow, MACD, RSI). Matches README / PLAN signal order.

Universe test expectation: **50** symbols (`test_nifty50_universe_count`).

---

## 4. Domain contracts (`models/trade.py`)

Primary API/mobile serialization sources:

- `GateResult`, `PatternResult`, `RejectionReason`, `TradePlan`, `TradeAnalysis`, `ScanResult`
- Enums: `Direction`, `GateType`, `Decision` (TRADE / NO_TRADE)
- `TradePlan` includes strategy version, `data_timestamp`, `scan_date`, holding period tuple, optional MACD/RSI/S&R

Mobile spec field lists align with these models; paper journal dicts are a **superset** of trade plan fields plus lifecycle fields (see `paper/positions.py`).

---

## 5. LLM layer

- Optional OpenAI-compatible client; template fallback when no key or numeric validation fails (`tests/tests_llm.py` — 6 tests).
- Env: `OPENAI_API_KEY`, `OPENAI_BASE_URL` / `OPENAI_API_BASE`, `OPENAI_MODEL` (default `gpt-4o-mini`).
- **Mobile implication:** Prefer server-held keys per spec; preserve numeric guardrails in API layer.

---

## 6. Test baseline

**Command:** `uv run pytest`  
**Recorded:** 2026-11-16 (after `.venv` rebuild on Python 3.13.15)

| Result | Value |
|--------|--------|
| Collected | 38 |
| Passed | **38** |
| Failed | 0 |
| Skipped | 0 |
| Duration | ~1.7–20s (cold vs warm) |

### 6.1 By module

| Module | Tests |
|--------|-------|
| `test_backtest.py` | 4 |
| `test_data.py` | 4 |
| `test_models.py` | 3 |
| `test_paper.py` | 2 |
| `test_patterns.py` | 9 |
| `test_strategy.py` | 8 |
| `test_strategy_config.py` | 2 |
| `tests_llm.py` | 6 |

### 6.2 Gaps vs. mobile spec §11

Not covered by current suite (to add in later phases):

- HTTP/API contract tests
- Golden fixtures for every gate rejection variant (partial coverage via unit tests)
- Mobile SQLite migrations / Tauri integration
- End-to-end scan with live yfinance (`integration` marker defined in `pyproject.toml` but **unused**)
- Max open positions paper test (only duplicate symbol tested)
- Journal JSON import/export

---

## 7. Tauri 2 and mobile toolchain (documentation check)

Verified against [Tauri v2 docs](https://v2.tauri.app) via Context7 (`/tauri-apps/tauri-docs`, plugins workspace):

| Capability | Status (official docs) |
|------------|-------------------------|
| Tauri 2 mobile | **Supported** — `tauri android init`, `tauri ios init` (iOS on macOS) |
| Dev workflow | `tauri android dev` / `tauri ios dev`; device or simulator selection |
| Build | `tauri android build`; icon via `tauri icon` |
| SQLite | Official **`tauri-plugin-sql`** with `--features sqlite` (Rust + JS bindings; `tauri add sql`) |
| Frontend | Userland React + Vite + TypeScript (standard Tauri 2 pattern) |

**Engineering constraints (not solved by Tauri alone):**

- Bundling **Python + pandas + pyarrow + TA-Lib + yfinance** inside the mobile WebView/Rust shell is **not** a documented, low-risk path for Android/iOS.
- Spec-recommended approach: **API-backed Python engine** for scans, analysis, backtest, market data, and server-mediated LLM; **local SQLite** for journal, settings, and cached read models.

**Local dev prerequisites (for Phase 2+):** Rust toolchain, mobile targets (Android SDK/NDK; Xcode for iOS), Node package manager, Tauri CLI 2.x.

---

## 8. Open unknowns and owner decisions

These block or shape Phase 1+; **no infrastructure was deployed in Phase 0.**

| ID | Topic | Question / note |
|----|--------|------------------|
| O1 | **API hosting** | Where will the production engine API run? (home LAN, private VPS, Tailscale, cloud VM, dev-only until further notice) |
| O2 | **Offline scans** | Is fully offline universe scanning on-device a hard requirement? If yes, API-only design is insufficient — needs Rust port or validated mobile Python runtime (large effort). |
| O3 | **Paper refresh on mobile** | Refresh uses `get_loader()` / yfinance today. Mobile should call API for bar updates **or** expose a paper-refresh endpoint to avoid duplicating exit rules in TypeScript. |
| O4 | **Journal import** | No `trades.json` in repo; import path must handle missing file and legacy row shapes. |
| O5 | **Manual journal on mobile** | Streamlit manual entries lack `id`/`status`; SQLite schema in spec is richer — migration must assign IDs and map `outcome` vs `status`. |
| O6 | **Scanner → Analysis navigation** | Streamlit does not pass scan date/symbol from scanner to analysis; mobile spec requires it — frontend-only routing state. |
| O7 | **Chart library** | Not chosen; must be validated in Tauri WebView on Android (and later iOS). |
| O8 | **API framework** | FastAPI vs alternatives — not decided; should support OpenAPI generation from Pydantic models. |

---

## 9. Phase 0 exit criteria

| Criterion | Met? |
|-----------|------|
| Full repo inspected (not repomix-only) | Yes |
| Manual journal behavior documented | Yes (§2.6) |
| Config defaults captured | Yes (§3) |
| Tests run, baseline recorded | Yes (§6) — 38/38 pass |
| Tauri 2 mobile + SQL plugin verified in docs | Yes (§7) |
| ADR for engine execution | Yes — [0001-mobile-engine-execution.md](./adr/0001-mobile-engine-execution.md) |
| Production hosting confirmed with owner | **Pending** (O1) |
| No business logic changed | Yes |

---

## 10. Recommended next phase

**Phase 1 — Extract and expose engine contracts:** Add versioned HTTP API wrapping `scan_universe`, `analyze_stock`, `run_backtest`, health/config/universe, market-data read, and trade explanations; generate OpenAPI; contract tests; keep Streamlit calling shared libraries unchanged.
````

## File: MOBILE_APP_SPEC.md
````markdown
# Trading Analyst Agent — Tauri Mobile Application Specification

**Document status:** Implementation specification for a coding agent  
**Source baseline:** `repomix-output.md` (repository snapshot supplied 2026-11-16)

**Important status clarification:** The supplied Python/Streamlit application is an experimental prototype that was never put into production or used as a regular operational system. Treat it as a product/logic discovery source only. Do not assume its strategy calculations, data quality, defaults, or outputs are validated. The mobile implementation must be based on explicitly reviewed rules and independently tested expected outcomes.  
**Target:** Android first; iOS supported by the same codebase  
**Application:** Trading Analyst Agent (TAA)  
**Migration principle:** Preserve trading semantics; replace the Streamlit presentation layer.

---

## 1. Mission and product boundary

Convert the existing Streamlit-based TAA into a mobile application using **Tauri 2**, targeting Android for the first release and iOS as a supported follow-on.

TAA is a personal end-of-day (EOD) swing-trading research tool. It answers:

> Given the selected EOD date and configured universe, are there technically qualified setups, and what exact trade parameters and qualification evidence did the deterministic engine produce?

The mobile application is a research, analysis, and paper-trading journal. It is **not** a brokerage application and must not submit real orders.

### Non-negotiable product principles

1. **Reviewed mobile-domain rules are the source of truth.** Entry, stop, target, quantity, qualification, and backtest calculations must be specified, reviewed, and tested for the mobile implementation. The existing Python prototype is evidence of intended behaviour, not an authoritative production oracle.
2. **LLM explains; it does not decide.** An LLM must never create, modify, or override trade numbers or qualification decisions.
3. **NO TRADE is a normal result.** Do not make an empty result look like an application error.
4. **Auditability over visual simplicity.** Users must be able to inspect gate results, rejection reasons, data timestamps, and strategy version.
5. **EOD only in the first mobile release.** Do not add intraday data, order execution, options, futures, news sentiment, or ML predictions.
6. **Personal-first and local-data-conscious.** Keep journal data on device by default. Do not introduce mandatory accounts or cloud sync.
7. **Android first, iOS-compatible architecture.** Avoid Android-only assumptions in domain logic, storage interfaces, navigation, and plugin use.

### Explicit non-goals

- Real brokerage integration or live order placement.
- Intraday/scalping strategies.
- Options or futures.
- Fundamental or news-based analysis.
- ML-generated price predictions.
- Strategy parameter optimization.
- Multi-user collaboration.
- Mandatory cloud account or subscription service.

---

## 2. Repository baseline and existing behavior

The coding agent must inspect the actual repository before implementation. The uploaded source is a Repomix snapshot, not a substitute for the working repository.

### Existing architecture

Current flow:

`Market data → Normalizer → Technical analysis → Qualification gates → Trade plan → Backtest / Streamlit / LLM`

Key implementation areas:

| Area | Existing source | Responsibility |
|---|---|---|
| App shell | `app.py` | Five-page Streamlit navigation |
| Dashboard | `pages/1_Dashboard.py` | Market status placeholder and daily scan summary |
| Scanner | `pages/2_Scanner.py` | Date-based universe scan, filters, qualified plans, paper-trade action |
| Stock analysis | `pages/3_Stock_Analysis.py` | Symbol/date analysis, pattern, gate checklist, trade plan, LLM explanation |
| Backtest | `pages/4_Backtest.py` | Date range, metrics, equity curve, trade log |
| Journal | `pages/5_Journal.py` | Paper/manual entries, realized and unrealized P&L, refresh and close actions |
| Strategy config | `config/strategy.yaml` | Strategy thresholds and data settings |
| Universe | `config/nifty50.csv` | NIFTY 50 symbol list |
| Data contract | `models/market.py` | `OHLCVBar`, `OHLCVSeries`, `DataLoader` protocol |
| Trade contract | `models/trade.py` | `TradePlan`, `TradeAnalysis`, `ScanResult`, gates, decisions |
| Data | `data/` | Yahoo Finance adapter, normalizer, parquet cache, loader factory |
| Patterns | `patterns/` | Candlestick, trend, S/R, Dow pattern detection |
| Indicators | `indicators/` | SMA, EMA, RSI, MACD |
| Strategy | `strategy/` | Scanner, qualification, risk, position sizing, trade plans, exits |
| Backtest | `backtest/` | Walk-forward engine, metrics, reports |
| Paper trading | `paper/positions.py` | Open, refresh, and close simulated positions |
| Journal storage | `ui/journal.py` | JSON file at `data/journal/trades.json` |
| LLM | `llm/analyst.py`, `llm/prompts.py` | OpenAI-compatible explanation layer |
| Tests | `tests/` | Existing unit and behavior tests |

### Existing screens and expected behavior

#### Dashboard

- Describes the application as an EOD swing scan over NIFTY 50.
- Market status is explicitly not connected yet.
- Shows strategy version and configured universe.
- Shows candidate, qualified, rejected, and no-pattern counts.
- Shows qualified setups or a no-qualified-trades state.
- Provides rejection aggregation by failed gate.
- Supports refreshing the scan.

Do not fabricate market-open/closed status in the mobile version. Continue to label the feed as unavailable until a real market-status provider is implemented.

#### Scanner

- Select a scan date, bounded to today and the previous three years.
- Filter results by `All`, `TRADE`, `REJECTED`, and `NO_PATTERN`.
- Show candidate, qualified, rejected, and no-pattern counts.
- Show qualified setups with symbol, pattern, direction, entry, stop, target, shares, and R:R.
- Show data timestamp.
- Allow a qualified setup to be opened as a paper trade.

#### Stock analysis

- Select a symbol from the configured universe.
- Select an analysis date, bounded to today and the previous three years.
- Show decision (`TRADE` or `NO_TRADE`), detected pattern, direction, strength, and entry reference.
- Show gate checklist with gate type, pass/fail, value, threshold, and message.
- Show the complete trade plan when qualified.
- Allow a qualified plan to be paper-traded.
- Offer optional LLM explanation.

#### Backtest

- Select start and end dates; reject start dates after end dates.
- Run the existing walk-forward backtest.
- Show metrics from `backtest.metrics.summarize`: total trades, win rate, profit factor, max drawdown, expectancy, Sharpe, total P&L, and average holding days.
- Show equity curve and trade log.
- Preserve the engine's initial capital and strategy configuration behavior.
- Do not silently change backtest assumptions during migration.

#### Journal

- Separate paper entries from manual entries.
- Separate open and closed paper positions.
- Show realized and unrealized P&L.
- Refresh open paper positions using EOD bars and the same stop, target, and maximum-holding rules used by the backtest.
- Support manual close of a paper position with an exit price and reason.
- Preserve notes, dates, direction, quantity, entry, stop, target, and outcome.
- The current source describes manual journal entries, but the supplied snapshot does not fully establish every manual-entry form field. Inspect the complete original screen before implementing that flow.

### Existing strategy semantics

The README documents the signal order as:

`Pattern → Prior Trend → Volume → S/R → Dow Structure → R:R ≥ 1.5 → MACD/RSI (confirmatory)`

The strategy is gate-based, not a weighted score. Keep mandatory gates distinct from confirmatory indicators.

The current default universe is the NIFTY 50 list in `config/nifty50.csv`. The current data adapter is Yahoo Finance via `yfinance`, with `.NS` suffix handling and daily OHLCV normalization. The `DataLoader` protocol is intended to keep the source pluggable.

### Existing LLM contract

`llm/prompts.py` instructs the LLM to explain a pre-computed plan in these sections:

- Thesis
- Evidence
- Risks
- Invalidation
- Summary

It must not alter or invent numeric values. `llm/analyst.py` falls back to a deterministic template when no provider key/client is available or the generated numbers fail validation. Preserve this safety behavior and test it independently.

### Known constraints and gaps to verify

The snapshot shows:

- Python dependencies include pandas, numpy, Pydantic, PyYAML, yfinance, pyarrow, TA-Lib, Streamlit, Plotly, OpenAI, and Matplotlib.
- Market status is not implemented.
- Journal persistence is currently JSON on the project filesystem.
- OHLCV cache is parquet on the project filesystem.
- Current app paths assume a desktop project directory.
- Current UI uses Streamlit caching and session state.
- No mobile authentication, sync, notifications, or real-time market feed is present.

The mobile migration must not assume that a Python process, Streamlit server, TA-Lib binary, or parquet cache can simply be bundled into a Tauri Android/iOS app.

---

## 3. Architecture decision — fully on-device execution

### 3.1 Product architecture

**The application must run independently on the phone. No Python service, laptop process, self-hosted API, or always-on application server is part of the architecture.**

Tauri 2 provides the cross-platform application shell. React/TypeScript provides the UI. Rust owns the domain engine, local persistence, market-data orchestration, and native integrations.

```text
                 ┌────────────────────────────┐
                 │       React + TypeScript   │
                 │ Dashboard / Scanner / ...  │
                 └──────────────┬─────────────┘
                                │ typed Tauri commands
                 ┌──────────────▼─────────────┐
                 │          Rust Core         │
                 │                            │
                 │ Trading engine             │
                 │ Indicators / patterns      │
                 │ Qualification / risk       │
                 │ Backtest / paper exits      │
                 │ Market-data orchestration  │
                 │ SQLite repositories        │
                 └───────┬───────────┬────────┘
                         │           │
                ┌────────▼───┐  ┌────▼──────────┐
                │ SQLite     │  │ HTTPS         │
                │ on device  │  │ Market data   │
                │            │  │ LLM (optional)│
                └────────────┘  └───────────────┘
```

Network access is permitted only for external services the app actually needs, such as market data and optional LLM explanations. It must never be required to reach a server running on the user's laptop.

### 3.2 Technology choices

| Layer | Technology | Responsibility |
|---|---|---|
| Mobile shell | Tauri 2 | Android and iOS packaging, native lifecycle |
| UI | React + TypeScript + Vite | Screens, forms, charts, navigation |
| Domain engine | Rust | All deterministic trading calculations |
| Local database | SQLite | Journal, cache metadata, scan history, settings |
| HTTP | Rust HTTP client | Market-data provider and optional LLM requests |
| Serialization | Serde | Typed domain/Rust domain results |
| Validation | Rust types + explicit validators | Domain invariants and external response validation |
| Charts | Mobile-WebView-compatible chart library | Candles, volume, equity curve |

Use a Rust workspace or clearly separated Rust modules so the engine is independent of Tauri commands. The engine must be testable with ordinary Rust unit tests.

### 3.3 No embedded Python runtime in production

Do not bundle Python, Streamlit, pandas, NumPy, PyArrow, or TA-Lib into the mobile application.

The existing Python code may remain in the repository temporarily as:

1. A discovery aid for understanding intended product behaviour and current implementation choices.
2. A source of candidate test scenarios and sample outputs, after those outputs are independently reviewed.
3. A way to identify calculations, assumptions, edge cases, and existing UI workflows.
4. An optional diagnostic comparison point during Rust development, never an unquestioned correctness oracle.

The Python/Streamlit application was an experimental prototype and was never put into production or used as a regular operational system. Do not assume its calculations, market-data handling, defaults, or edge-case behaviour are validated. Identify unverified assumptions and surface material strategy decisions for product-owner approval.

The production mobile binary must not need Python installed anywhere.

### 3.4 Rust engine port

Implement the reviewed trading-domain rules in Rust. Use the existing Python prototype to discover current intent and candidate semantics, but do not blindly port it or preserve defects merely to achieve parity. Organize the Rust implementation into modules aligned with the current Python concepts:

```text
src-tauri/src/
├── lib.rs
├── commands/
│   ├── scans.rs
│   ├── analysis.rs
│   ├── backtests.rs
│   ├── journal.rs
│   ├── market_data.rs
│   └── settings.rs
├── domain/
│   ├── market.rs
│   ├── trade.rs
│   ├── config.rs
│   └── errors.rs
├── data/
│   ├── provider.rs
│   ├── normalizer.rs
│   ├── cache.rs
│   └── adapters/
├── indicators/
│   ├── moving_average.rs
│   ├── rsi.rs
│   ├── macd.rs
│   └── bollinger.rs
├── patterns/
│   ├── single_candle.rs
│   ├── multi_candle.rs
│   ├── trend.rs
│   ├── support_resistance.rs
│   └── dow.rs
├── strategy/
│   ├── scanner.rs
│   ├── qualification.rs
│   ├── risk.rs
│   ├── position_sizing.rs
│   ├── trade_plan.rs
│   └── exit_rules.rs
├── backtest/
│   ├── engine.rs
│   ├── metrics.rs
│   └── reports.rs
├── paper/
│   └── positions.rs
├── persistence/
│   ├── database.rs
│   ├── migrations.rs
│   ├── journal_repository.rs
│   ├── market_cache_repository.rs
│   └── history_repository.rs
└── llm/
    ├── client.rs
    ├── prompts.rs
    └── validation.rs
```

The agent may adjust the layout to suit Rust conventions but must preserve these separations.

### 3.5 Tauri command contract

The React application calls typed Tauri commands. It must not call Python or a localhost service.

Implement commands equivalent to:

- `get_app_status`
- `get_strategy_config`
- `get_universe`
- `run_scan`
- `analyze_stock`
- `load_ohlcv`
- `run_backtest`
- `get_backtest_status` if execution is asynchronous
- `open_paper_position`
- `refresh_paper_positions`
- `close_paper_position`
- `list_journal_entries`
- `create_manual_journal_entry`
- `update_journal_entry`
- `export_journal`
- `import_journal`
- `explain_trade`
- `get_settings`
- `update_settings`

Use Serde request/response structs. Do not pass untyped JSON blobs for core domain objects. Keep command handlers thin: validate inputs, call domain services, return typed results.

Long scans and backtests must not block the WebView/UI thread. Use appropriate async commands or background work with progress/status reporting. Avoid holding SQLite transactions open while network calls are in progress.

### 3.6 Market-data provider strategy

The phone retrieves market data directly from an external provider over HTTPS.

The existing `yfinance` adapter cannot simply be reused because it is a Python library. The Rust application needs a new provider adapter implementing the same conceptual contract.

Define a provider trait such as:

- `fetch_daily_ohlcv(symbol, start_date, end_date)`
- `provider_name()`
- `supports_adjusted_prices()`
- `data_timestamp(...)`

**Phase 0 must research and recommend a suitable provider for Indian equities and personal EOD use.** Evaluate:
- NIFTY 50 symbol coverage.
- NSE symbol mapping and `.NS` equivalence.
- Historical daily OHLCV depth.
- Adjusted versus unadjusted price behavior.
- Split/dividend adjustment policy.
- Rate limits and terms of use.
- API key requirements and whether a personal mobile client is permitted.
- Reliability, cost, and availability from Android/iOS networks.

Do not assume an unofficial Yahoo Finance endpoint is stable or permitted for production use. Do not scrape websites as a shortcut. Do not hardcode a provider until its current terms, API behavior, and data quality have been verified.

Keep a provider interface so the source can be changed without rewriting the trading engine. If the selected provider requires a key, store it in native secure storage, not in SQLite or source code.

### 3.7 Local-first operation and network boundaries

The following must work without internet:

- Opening the app.
- Viewing saved journal entries and paper positions.
- Creating and editing manual journal entries.
- Viewing previously cached scans, analysis, charts, and backtests.
- Running scans and backtests against locally cached OHLCV history.
- Refreshing local calculations when sufficient cached data is available.
- Deterministic template explanations.

The following require connectivity:

- Downloading missing or newer market data.
- LLM explanations from a hosted model provider.
- Checking for provider/API status.

A scan may run offline only if the local cache contains the full required lookback window for every symbol in the selected universe. If data is incomplete, show which symbols are missing data and offer a download when online. Never silently run a partial universe scan and present it as complete.

### 3.8 Local execution and performance

- Use Rust for CPU-intensive indicator, pattern, scan, and backtest calculations.
- Keep computation off the UI thread.
- Add progress reporting for full-universe scans and long backtests.
- Avoid unnecessary cloning of large OHLCV arrays.
- Use bounded concurrency for provider downloads.
- Respect provider rate limits and retry policies.
- Persist downloaded bars incrementally so app termination does not discard all progress.
- Make scan/backtest operations cancellable where practical.
- Profile on a representative mid-range Android device, not only a desktop simulator.

---

## 4. Navigation and information architecture

Use a mobile-first bottom navigation with five primary destinations:

1. Dashboard
2. Scanner
3. Analysis
4. Backtest
5. Journal

Settings should be accessible from the Dashboard header or a global overflow menu, not a sixth primary tab.

Requirements:

- Preserve Android system back behavior.
- Preserve navigation state when moving between Scanner and Analysis.
- Tapping a symbol in Scanner opens Analysis with that symbol and scan date preselected.
- Tapping a paper-trade action opens a confirmation step and then the Journal.
- Support compact phones and larger phones; adapt tablet layouts to use available width.
- Respect safe areas, status bar, keyboard, and system navigation insets.
- Use accessible labels, sufficient contrast, scalable text, and touch targets appropriate for mobile.

---

## 5. Functional requirements by screen

### 5.1 Dashboard

**Purpose:** Fast summary of the latest selected EOD scan.

Components:

- App title and Settings entry.
- Scan date and last successful scan timestamp.
- Strategy version and universe.
- Four summary metrics: Candidates, Qualified, Rejected, No pattern.
- Qualified setup list with symbol, direction, pattern, R:R, entry, stop, target.
- Rejection summary grouped by failed gate.
- Explicit `NO TRADE` empty state.
- Refresh action.

Behavior:

- Initial load may display the most recent cached scan.
- Refresh requests a new scan for the selected date.
- Show loading, success, stale-cache, offline, and error states distinctly.
- If there is no cached result and the API is unavailable, show a retry state rather than an empty scan.
- Do not label a cached result as current without showing its data timestamp.
- The current market-status feed is not connected; do not invent market status.

Acceptance criteria:

- User can distinguish no qualified trades from scan failure.
- Summary counts match the returned `ScanResult`.
- Each qualified row opens Analysis for the same symbol/date.
- Refresh does not create duplicate scan history entries for the same request unless the user explicitly saves a run.

### 5.2 Scanner

Controls:

- Scan date picker.
- Decision filter: All, TRADE, REJECTED, NO_PATTERN.
- Run/refresh scan.

Results:

- Summary metrics.
- Qualified trade cards.
- Rejected rows with failed gate and message.
- No-pattern rows.
- Data timestamp, strategy version, universe.
- Sort by symbol, R:R, pattern, or direction only if sorting does not change engine decisions.

Behavior:

- Keep all three result categories.
- Filters change presentation only, not the underlying scan.
- Tap any symbol to open Analysis.
- Qualified cards expose a Paper trade action.
- Paper trade action must check for an existing open paper position for the symbol and respect the configured maximum open positions. The current engine enforces these rules; preserve them.
- Show a clear duplicate/max-position validation error from the domain layer.

Acceptance criteria:

- Filter counts and visible rows are consistent.
- No client-side qualification logic is introduced.
- A paper trade cannot be created twice for the same symbol while an existing paper position is open.

### 5.3 Stock Analysis

Controls:

- Symbol selector/search over configured universe.
- Analysis date picker.
- Analyze action.

Sections:

1. Decision banner: TRADE or NO TRADE.
2. Pattern summary: pattern, direction, strength, entry reference.
3. Gate checklist: gate, mandatory/confirmatory type, pass/fail, actual value, threshold, message.
4. Trade plan: entry, stop, target, R:R, volume ratio, support, resistance, shares, holding period, MACD, RSI.
5. Data provenance: source, data timestamp, strategy version, analysis date.
6. Optional explanation section.

Behavior:

- Analysis must use the selected date and symbol.
- The UI must not calculate or adjust the trade plan.
- Missing optional values display as “Not available”, not zero.
- Show rejection detail and failed gate when no trade qualifies.
- Explain action is optional and must not block access to the deterministic plan.
- Paper trade action appears only when a valid trade plan exists.

Chart:

- Display daily OHLC candlesticks and volume if the API supplies bars.
- Clearly identify the analysis date and latest available bar.
- Do not imply intraday updates.
- Overlays such as moving averages must be sourced from on-device engine-computed values or be independently parity-tested.
- If chart data is unavailable, keep the rest of the analysis usable.

Acceptance criteria:

- Every displayed trade number equals the Rust domain result.
- Gate ordering and gate values match on-device engine results.
- Analysis with no pattern and analysis rejected by a gate are distinguishable.
- A selected symbol/date is preserved when navigating back.

### 5.4 Backtest

Controls:

- Start date.
- End date.
- Optional symbol subset, defaulting to configured universe.
- Run backtest action.

Validation:

- Start date must be on or before end date.
- Reject unsupported or excessively large requests with a clear explanation.
- Confirm before a potentially long full-universe run.
- Do not change initial capital, transaction cost assumptions, or strategy configuration without an explicit product decision.

Results:

- Total trades.
- Win rate.
- Profit factor.
- Max drawdown.
- Expectancy.
- Sharpe ratio.
- Total P&L.
- Average holding days.
- Equity curve.
- Trade log.
- Backtest date range, strategy version, data source/timestamp, and run ID.

Behavior:

- Backtest runs on the engine service, not on the React UI thread.
- Use a job ID and polling or a suitable asynchronous job mechanism for long-running runs.
- Allow the user to leave the screen while the job runs; show completion when returning.
- Persist completed summary and metadata locally. Persist full trade rows only if storage size is reasonable.
- Provide retry/cancel behavior where supported by the API.
- Do not silently reuse a previous result for a different request.

Acceptance criteria:

- Metrics match `backtest.metrics.summarize`.
- Equity curve values match on-device engine output.
- Empty trade results render cleanly.
- A failed backtest is not displayed as a successful zero-trade backtest.

### 5.5 Journal

The Journal is the primary local-data feature and must remain usable offline.

Sections:

- Open paper positions.
- Closed paper positions.
- Manual trades/entries.
- Realized P&L and unrealized P&L summaries.
- Last refresh timestamp and data freshness.

Paper position fields to preserve from `paper/positions.py`:

- `id`
- `type`
- `status`
- `symbol`
- `trade_date`
- `direction`
- `entry`
- `stop`
- `target`
- `shares`
- `pattern`
- `prior_trend`
- `rr`
- `scan_date`
- `max_holding_days`
- `notes`
- `created_at`
- `mark_price`
- `unrealized_pnl`
- `marked_at`
- `exit_date`
- `exit_price`
- `exit_reason`
- `pnl`
- `pnl_pct`
- `outcome`
- `closed_at`

Actions:

- Open paper position from a qualified plan.
- Add/edit manual journal entry according to the existing manual-entry behavior after inspecting the original full screen.
- Refresh open paper positions.
- Manually close an open paper position with exit price, exit date, and reason.
- View details and notes.
- Filter by open/closed, symbol, and type.

Important:

- Paper refresh uses the same stop, target, and maximum-holding rules as the backtest.
- The mobile app must not reimplement exit-rule calculations independently.
- Paper-position refresh and close calculations run in the on-device Rust engine. Keep journal writes transactional and preserve an audit event for each state transition.
- Manual entries must remain available offline.
- Do not overwrite local user edits with stale cached market data or a stale in-memory journal snapshot.
- Require confirmation before closing or deleting an entry.
- Preserve an audit trail for state-changing actions.

Acceptance criteria:

- Journal opens and displays locally stored entries without network connectivity.
- Creating a manual entry works offline.
- Opening a paper position enforces duplicate-symbol and max-open-position constraints.
- Refresh shows the last update timestamp and any symbols for which fresh data was unavailable.
- Manual close calculates P&L using the established engine contract and records the close reason.
- Relaunching the app does not lose entries.

### 5.6 Settings

Include:

- Market-data provider configuration.
- Connection test.
- Local engine version and provider connectivity.
- Strategy version and universe summary.
- LLM explanation availability/status.
- Data freshness information.
- Local database diagnostics and export.
- Privacy information.
- App version and build information.

Do not provide a field for pasting an API secret into ordinary preferences unless it is stored using a native secure-storage mechanism. If user-provided keys are supported, store them in Keychain/Android Keystore via a vetted plugin and never in SQLite, logs, or plain preferences.

---

## 6. Local persistence and data model

### 6.1 SQLite

Use SQLite for app-owned state. Store the database in the platform's application-private data directory. Do not place the live database directly in iCloud Drive or a user-visible shared folder.

Reason: SQLite relies on locking and journaling semantics that are not safe when multiple devices or file-provider sync processes manipulate the same live database file. If cross-device transfer is later required, implement explicit export/import or a sync protocol rather than sharing the active database file.

### 6.2 Initial schema

Create versioned migrations.

#### `journal_entries`

- `id TEXT PRIMARY KEY`
- `entry_type TEXT NOT NULL` — `paper` or `manual`
- `status TEXT NOT NULL` — `open` or `closed`
- `symbol TEXT NOT NULL`
- `trade_date TEXT NOT NULL`
- `direction TEXT`
- `entry_price REAL`
- `stop_price REAL`
- `target_price REAL`
- `shares INTEGER`
- `pattern TEXT`
- `prior_trend TEXT`
- `rr REAL`
- `scan_date TEXT`
- `max_holding_days INTEGER`
- `notes TEXT`
- `exit_date TEXT`
- `exit_price REAL`
- `exit_reason TEXT`
- `pnl REAL`
- `pnl_pct REAL`
- `outcome TEXT`
- `mark_price REAL`
- `unrealized_pnl REAL`
- `marked_at TEXT`
- `created_at TEXT NOT NULL`
- `updated_at TEXT NOT NULL`
- `closed_at TEXT`
- `source_trade_plan_json TEXT` — optional immutable source snapshot

#### `scan_history`

- `id TEXT PRIMARY KEY`
- `scan_date TEXT NOT NULL`
- `universe TEXT NOT NULL`
- `strategy_version TEXT NOT NULL`
- `data_timestamp TEXT`
- `created_at TEXT NOT NULL`
- `result_json TEXT NOT NULL`

#### `analysis_history`

- `id TEXT PRIMARY KEY`
- `symbol TEXT NOT NULL`
- `analysis_date TEXT NOT NULL`
- `strategy_version TEXT NOT NULL`
- `data_timestamp TEXT`
- `created_at TEXT NOT NULL`
- `result_json TEXT NOT NULL`

#### `backtest_runs`

- `id TEXT PRIMARY KEY`
- `start_date TEXT NOT NULL`
- `end_date TEXT NOT NULL`
- `symbols_json TEXT`
- `strategy_version TEXT NOT NULL`
- `created_at TEXT NOT NULL`
- `status TEXT NOT NULL`
- `summary_json TEXT`
- `result_reference TEXT`

#### `app_settings`

- `key TEXT PRIMARY KEY`
- `value_json TEXT NOT NULL`
- `updated_at TEXT NOT NULL`

#### `audit_events`

- `id TEXT PRIMARY KEY`
- `entity_type TEXT NOT NULL`
- `entity_id TEXT NOT NULL`
- `action TEXT NOT NULL`
- `payload_json TEXT`
- `created_at TEXT NOT NULL`

Do not persist API credentials in `app_settings`.

### 6.3 Migration and import

- Add a one-time import path for existing `data/journal/trades.json`.
- Preserve original IDs and all known fields.
- Make import idempotent.
- Validate malformed entries and report skipped rows; do not silently discard data.
- Keep the original JSON untouched until the user confirms successful import.
- Provide export to JSON or CSV.
- Database migrations must be forward-only and tested against a database fixture from the previous version.

### 6.4 Backup and cross-device transfer

Initial release:

- Export journal to a user-selected file.
- Import a previously exported journal with preview and conflict handling.
- Never merge blindly by symbol; use stable entry IDs.
- Do not implement live SQLite-on-iCloud sharing.
- Consider encrypted backup/sync as a separately scoped feature.

---

## 7. Market data, caching, and freshness

### Existing behavior to preserve

- `data/adapters/yfinance_loader.py` uses Yahoo Finance daily history with adjusted prices and `.NS` suffix handling.
- `data/normalizer.py` standardizes OHLCV columns, removes duplicate dates, sorts dates, drops missing OHLC rows, fills missing volume with zero, and removes invalid high/low rows.
- `data/cache.py` stores parquet by symbol with metadata.
- `data/loader.py` wraps a provider with caching and exposes a `DataLoader` interface.

The mobile app must preserve the normalized OHLCV contract and the currently intended adjusted-price behavior, but must independently verify how the selected provider represents corporate actions.

### Mobile implementation

- Implement provider adapters in Rust using HTTPS.
- Store normalized daily bars in SQLite initially; evaluate a compact local format only if profiling shows SQLite is insufficient.
- Use a provider-independent repository interface.
- Cache by symbol, date range, provider, adjustment mode, and schema version.
- Store provider name, fetch timestamp, last bar date, adjustment mode, and data coverage metadata.
- Download missing ranges incrementally.
- Use bounded concurrency and provider-aware rate limiting.
- Retry transient failures with backoff; do not retry permanent authentication or entitlement failures indefinitely.
- Keep cached bars available offline.
- Display source and timestamp on every screen where market data influences a result.
- Distinguish fresh, stale, unavailable, and cached data.
- Do not label delayed or historical data as live.
- Handle market holidays and missing bars without fabricating candles.
- Do not trigger repeated requests on every render or navigation event.
- The mobile UI must not assume the current date is a trading day.

### Offline scan completeness

Before running a full-universe scan, verify that every symbol has the required historical lookback through the requested date. If not:

1. Identify missing symbols and date ranges.
2. If online, offer to download the missing data.
3. If offline, offer a clearly labelled partial analysis only if the user explicitly chooses it.
4. Never label a partial scan as a full-universe scan.
5. Record completeness and data provenance in scan history.

### Data quality safeguards

- Reject malformed provider responses.
- Validate OHLC relationships and date ordering.
- Preserve null/missing values rather than converting unknown prices to zero.
- Surface empty datasets and provider errors distinctly.
- Do not change the existing adjusted-price convention without a separately reviewed migration and Python/Rust backtest comparison.
- Add corporate-action fixtures for splits and dividends.
- Keep raw provider payloads only when needed for diagnostics and never store API secrets with them.

## 8. LLM explanation and security

### LLM behavior

- Explanations are optional.
- The deterministic trade plan is always visible without an LLM call.
- Use the existing system prompt and sections.
- Preserve the template fallback.
- Validate generated numeric tokens against the plan; if validation fails, return the template.
- Never let LLM output change decision, entry, stop, target, shares, or risk/reward.
- Show an “AI-generated explanation” label and the model/provider metadata when available.
- Do not present generated prose as financial advice or a guaranteed outcome.

### API key handling

There is no application on-device engine in this architecture. LLM explanations are optional external calls made directly from the device.

Preferred options, in order:

1. Deterministic template explanation works entirely offline and requires no key.
2. If the user enables hosted LLM explanations, accept a user-supplied provider key and store it only in Android Keystore/iOS Keychain through a maintained secure-storage plugin.
3. Never embed a shared developer-owned API key in the mobile binary. A key embedded in an app can be extracted.
4. Never store keys in SQLite, ordinary preferences, journal exports, source code, or logs.
5. Explain that direct-to-provider calls expose the user's request and trade-plan context to that provider under its terms.
6. Provide a clear remove-key action and redact secrets from crash reports.

Keep the LLM provider behind a Rust trait so providers can be swapped. If no key or connectivity exists, use the deterministic template.

### Tauri security

- Use a strict Content Security Policy.
- Restrict Tauri capabilities to the minimum commands/plugins required.
- Do not grant broad filesystem or shell access to the WebView.
- Validate all data crossing the Rust/JS boundary.
- Use HTTPS for production API traffic.
- Do not disable TLS verification.
- Avoid logging personal journal notes or credentials.
- Treat remote Rust domain results and LLM text as untrusted display content.
- Keep dependencies pinned and review plugin maintenance/security.

---

## 9. Platform requirements

### Android — first release

- Tauri 2 Android build.
- Test on at least one current Android emulator and one physical Android device.
- Use application-private storage for SQLite.
- Handle app pause/resume and process death.
- Handle Android back navigation.
- Verify keyboard behavior on date and numeric inputs.
- Verify offline mode and network transitions.
- Provide an app icon, splash screen, package identifier, versioning, and signing instructions.
- Do not request permissions that are not needed.
- No background location, contacts, microphone, or camera permissions are required by the current feature set.

### iOS — supported follow-on

- Maintain the same React feature implementation and domain contracts.
- Build using Tauri 2 iOS tooling on macOS.
- Use app-private storage and iOS secure storage where needed.
- Verify safe areas, keyboard dismissal, navigation gestures, app lifecycle, and file import/export.
- Verify Keychain behavior if user-supplied secrets are later supported.
- Verify file export/import through the iOS document picker.
- Do not assume Android plugin support implies iOS support.
- No App Store submission or distribution is part of Android MVP unless separately requested.

### Tablet support

- Responsive layouts should work on Android tablets and iPads.
- Use wider two-column layouts for charts and detail panels when appropriate.
- Do not create a separate tablet codebase.

---

## 10. Error, loading, and offline states

Every asynchronous feature must implement:

- Initial loading.
- Refreshing.
- Success.
- Empty result.
- Stale cached result.
- Offline with cache.
- Offline without cache.
- provider error.
- Invalid response.
- Timeout.
- User cancellation where applicable.

Use actionable messages. Example:

- “No qualified setups for this date” is a valid scan result.
- “Could not run scan because the analysis service is unreachable” is an error.
- “Showing the last saved scan from [timestamp]” is a stale-cache state.

Do not convert errors to empty lists or zero metrics.

---

## 11. Testing and validation strategy

### 11.1 Assess the Python prototype; define approved expected behaviour

Before implementing the Rust engine:

1. Inventory existing tests and record their results, but do not treat passing tests as proof of production correctness.
2. Extract candidate fixtures from representative OHLCV datasets, edge cases, and prototype outputs.
3. Review fixture expectations against documented strategy rules and obtain approval for material ambiguities.
4. Label each fixture as approved expected behaviour, prototype observation pending review, or known discrepancy.
5. Do not use the Python implementation as the release acceptance oracle. The approved rule specification and independently reviewed test expectations are authoritative.

Candidate scenarios include:
   - Qualified long trade.
   - Qualified short trade.
   - Rejected trade at each mandatory gate.
   - No-pattern result.
   - Missing optional indicator.
   - Empty/missing market data.
   - Paper trade stop exit.
   - Paper trade target exit.
   - Maximum-holding-period exit.
   - Backtest metrics and equity curve.
4. Record strategy version and exact fixture inputs.
Keep the Python prototype available temporarily as a comparison aid, if useful; it is not the reference implementation for correctness.

### 11.2 Rust engine and provider tests

- Serialization and Tauri command contract tests.
- Schema validation for requests and responses.
- Date boundary tests.
- Invalid symbol tests.
- Empty-data tests.
- Provider timeout and retry tests.
- Cache freshness tests.
- Backtest job lifecycle tests.
- LLM numeric-guardrail tests.
- Paper-position duplicate and max-position tests.

### 11.3 Frontend tests

- Unit tests for formatting and view-model mapping.
- Component tests for each screen's loading/error/empty/success states.
- Navigation tests, including Scanner → Analysis → back.
- Form validation tests.
- Journal offline CRUD tests.
- Import/export round-trip tests.
- No client-side trading calculation tests should be necessary because such logic must not exist in the frontend.

### 11.4 Native integration tests

- SQLite creation and migrations on Android.
- SQLite creation and migrations on iOS.
- App restart persistence.
- Network loss and recovery.
- File export/import.
- Keyboard and safe-area behavior.
- Deep navigation and Android back.
- Build and launch on physical devices.

### 11.5 Release validation gate

A mobile release is blocked by failures against the approved mobile-domain specifications, reviewed fixtures, and risk controls. Differences from the Python prototype must be investigated and documented, but do not automatically block release: the prototype may contain unvalidated behaviour or defects. Any intentional divergence must have an explicit rationale and approval.

---

## 12. Implementation phases and coding-agent execution plan

The agent must work in small, reviewable phases. Do not implement all features in one large change. The Python application is a prototype only; feature discovery is not the same as validation of the trading strategy.

### Phase 0 — Repository reconnaissance and baseline

Tasks:

1. Inspect the full repository, not only the Repomix snapshot.
2. Read `README.md`, `PLAN.md`, `config/strategy.yaml`, all five Streamlit pages, journal code, paper trading code, data layer, engine, models, and tests.
3. Identify actual manual journal behavior and all config defaults.
4. Run existing tests and record failures before making changes.
5. Verify the target Tauri 2 version and Android/iOS plugin support from current official documentation.
6. Research Indian-equity EOD data providers and verify API access, terms, coverage, adjusted-price behavior, rate limits, and mobile-client suitability.
7. Write architecture decision records for Rust engine port, market-data provider, SQLite storage, and LLM key handling.
8. Create a prototype-to-Rust module/behaviour mapping and identify numerical, data-quality, and strategy-rule validation risks.

Deliverables:

- `docs/mobile-migration-baseline.md`
- `docs/adr/0001-on-device-rust-engine.md`
- `docs/adr/0002-market-data-provider.md`
- Python prototype test inventory and reviewed candidate fixtures.
- Prototype assessment and Rust implementation checklist.

Exit criteria: on-device execution and provider decisions are documented; no production business logic changed.

### Phase 1 — Establish reviewed fixtures and Rust domain contracts

Tasks:

1. Preserve the Python prototype unchanged initially so it remains available for inspection.
2. Inventory strategy rules, formulas, thresholds, data assumptions, and known gaps.
3. Create deterministic fixtures from representative, sanitized OHLCV datasets and edge cases.
4. Review expected outcomes independently; mark prototype-derived expectations as provisional until approved.
5. Define Rust domain structs corresponding to the approved mobile-domain concepts.
6. Define numerical precision, rounding, missing-value, date, and timezone rules explicitly.
7. Add fixture serialization and a Rust test harness for the approved rules. Python comparisons may be used diagnostically, not as the correctness gate.
8. Create the Rust workspace/module skeleton without porting all logic at once.

Deliverables:

- Golden fixture set.
- Rust domain contracts.
- Rust rule-validation harness, with optional diagnostic comparison to the Python prototype.

Exit criteria: fixtures are reproducible, expected outcomes are reviewed or explicitly marked provisional, and the Rust test harness validates approved rules without depending on Python at runtime.

### Phase 2 — Tauri foundation, SQLite, and Android shell

Tasks:

1. Initialize Tauri 2 with React, TypeScript, and Vite.
2. Enable strict TypeScript.
3. Configure Android target and app identifiers.
4. Add native SQLite layer and migration framework.
5. Add typed Tauri command bridge; do not add a localhost or remote application API client.
6. Add navigation shell and responsive design tokens.
7. Add Settings for market-data provider configuration, secure key management if required, data diagnostics, and export/import.
8. Verify app-private database storage and restart persistence.

Deliverables:

- Android app shell.
- SQLite initialization and migrations.
- Typed Tauri command bridge.

Exit criteria: app builds and launches on emulator and physical Android device; DB survives app restart.

### Phase 3 — Implement the Rust data and trading engine

Tasks:

1. Implement the OHLCV normalizer and provider trait.
2. Implement the selected provider adapter after Phase 0 provider approval.
3. Implement local cache and incremental downloads.
4. Port indicators and patterns module by module.
5. Port trend, volume, S/R, Dow, qualification, risk, and position sizing.
6. Port scan and single-stock analysis.
7. Validate every module against approved fixtures and documented rule expectations; compare with Python prototype outputs only to identify and investigate differences.
8. Port exit rules and paper-position calculations.
9. Port backtest and metrics only after scan and trade-plan rules have been validated against approved fixtures.

Deliverables:

- On-device Rust engine.
- Direct market-data provider integration.
- Rust validation report, including documented differences from the Python prototype.

Exit criteria: all mandatory engine outputs pass approved rule-based fixtures and safety checks; prototype divergences are explained and resolved or explicitly accepted; no server is required.

### Phase 4 — Dashboard, Scanner, and Analysis

Tasks:

1. Implement Dashboard.
2. Implement Scanner and all three result categories.
3. Implement Analysis and gate checklist.
4. Add chart display using locally cached OHLCV.
5. Add paper-trade creation entry point.
6. Add data provenance, offline completeness, and stale-cache states.

Deliverables:

- Working scan-to-analysis workflow.

Exit criteria: all visible numbers and gate results match Rust domain results; no trading logic in frontend.

### Phase 5 — Journal and paper trading

Tasks:

1. Implement SQLite journal repository and domain service.
2. Add JSON journal importer from `data/journal/trades.json`.
3. Add manual-entry workflow matching existing behavior.
4. Add paper position creation with duplicate/max-position checks.
5. Add refresh and close flows using on-device engine paper-position logic.
6. Add audit events and export/import.

Deliverables:

- Offline-capable Journal.
- Legacy journal migration tool.

Exit criteria: data survives restart, import is idempotent, and paper trading passes approved rule-based tests and accounting invariants.

### Phase 6 — Backtest and LLM

Tasks:

1. Implement backtest request, job status, results, chart, and trade log.
2. Implement optional explanation request.
3. Preserve template fallback and numeric validation.
4. Add clear service-unavailable behavior.
5. Add metadata and history for completed runs.

Deliverables:

- Mobile backtest screen.
- Optional LLM explanation.

Exit criteria: backtest metrics pass independently reviewed fixtures and accounting invariants; any differences from the prototype are explained; invalid LLM numeric output is rejected.

### Phase 7 — iOS enablement

Tasks:

1. Build the same Tauri app for iOS.
2. Verify plugin compatibility and replace unsupported plugins if required.
3. Test SQLite, file import/export, safe areas, keyboard, navigation, and lifecycle.
4. Test on a physical iPhone and iPad if available.
5. Document signing and local development steps.

Deliverables:

- iOS build and test report.

Exit criteria: all P0 workflows operate on iOS with the same domain behavior as Android.

### Phase 8 — Hardening and release

Tasks:

1. Run full on-device engine and frontend test suites.
2. Run Android/iOS smoke tests.
3. Verify CSP, Tauri capabilities, TLS, secret handling, and logs.
4. Verify offline and stale-data behavior.
5. Test migration from the existing journal.
6. Produce release notes and build instructions.

Exit criteria: release checklist signed off; no known P0 defects.

---

## 13. Priority and acceptance matrix

| Priority | Capability | Release requirement |
|---|---|---|
| P0 | Tauri Android app shell | Android MVP |
| P0 | Local engine status/config/universe | Android MVP |
| P0 | Dashboard | Android MVP |
| P0 | Scanner with TRADE/REJECTED/NO_PATTERN | Android MVP |
| P0 | Stock analysis and gate checklist | Android MVP |
| P0 | SQLite journal and legacy JSON import | Android MVP |
| P0 | Paper position open/refresh/close | Android MVP |
| P0 | Data timestamp and stale/offline states | Android MVP |
| P1 | Backtest screen | Android MVP target; may follow if schedule requires |
| P1 | LLM explanation | Android MVP target; optional feature |
| P1 | Export/import journal | Android MVP |
| P1 | iOS build and validation | iOS follow-on |
| P2 | Tablet-optimized split layouts | Progressive enhancement |
| P2 | Encrypted backup/sync | Future, separately scoped |
| Out | Real order execution | Not planned |
| Out | Intraday/live market feed | Not planned |

The agent must not silently drop P0 features. If the implementation schedule requires deferral, report it and obtain approval.

---

## 14. Definition of done

The mobile migration is complete when:

1. Android app installs and launches on a physical device.
2. iOS app builds and passes the same core workflow tests.
3. Dashboard, Scanner, Analysis, Backtest, and Journal are available.
4. The configured universe and strategy version come from the on-device engine.
5. A user can run an EOD scan and inspect qualified, rejected, and no-pattern results.
6. A user can inspect a symbol's pattern, gate results, and trade plan.
7. A user can open, refresh, and close paper positions.
8. Manual journal entries work offline.
9. Existing JSON journal data can be imported without data loss.
10. Backtest metrics and trade outcomes pass approved fixtures, documented calculation rules, and accounting invariants; differences from the unvalidated Python prototype are investigated rather than blindly copied.
11. LLM explanations cannot alter or introduce trade numbers.
12. Data source and timestamp are visible wherever market data is used.
13. Offline, stale-cache, empty, and error states are distinct.
14. No brokerage order execution exists.
15. Existing Python prototype tests remain runnable where practical, but passing them is not a mobile release criterion.
16. No API secrets are embedded in the mobile application.

---

## 15. Instructions to the coding agent

Follow these instructions throughout execution:

- Treat this file as the implementation contract.
- Inspect the actual source before editing; this specification is based on a packed snapshot and may omit files or later changes.
- Do not treat Repomix output as an editable source tree.
- Do not rewrite the trading engine as part of the initial UI migration.
- Do not duplicate strategy logic in TypeScript.
- Do not change strategy thresholds, pattern definitions, risk sizing, exit rules, adjusted-price behavior, or backtest assumptions without explicit approval.
- Keep the prototype runnable during migration where practical for behaviour discovery. Feature parity is not the sole goal: validate and improve the product rules before adopting them in the mobile app.
- Work phase by phase and commit coherent changes.
- Add tests with each feature; do not postpone all testing to the end.
- Keep API contracts typed and versioned.
- Use native secure storage for secrets; never hardcode secrets.
- Do not add unnecessary device permissions.
- Do not assume a Tauri plugin supports both Android and iOS; verify before adoption.
- Do not claim offline scanning while the engine is on-device.
- Do not put a live SQLite database in an iCloud-synced folder.
- When blocked by a missing product decision, stop and ask one focused question rather than inventing behavior.
- At the end of each phase, report: files changed, tests run, test results, known gaps, and the next phase.
- Do not deploy on-device engine infrastructure, create public endpoints, or publish mobile builds without explicit approval.

### First action

Start with **Phase 0 only**. Inspect the full working repository and produce the prototype assessment, provider evaluation, and architecture decision records. Explicitly distinguish implemented behaviour from validated strategy rules. Identify calculations and assumptions that require product-owner review. Do not begin UI implementation until the on-device Rust execution model, market-data provider suitability, approved rule definitions, numerical risks, and journal migration behaviour are understood.
````

## File: backtest/metrics.py
````python
"""Backtest performance metrics."""

from __future__ import annotations

import math

import pandas as pd

from backtest.engine import BacktestTrade


def win_rate(trades: list[BacktestTrade]) -> float:
    if not trades:
        return 0.0
    wins = sum(1 for t in trades if t.pnl > 0)
    return wins / len(trades)


def profit_factor(trades: list[BacktestTrade]) -> float:
    gross_profit = sum(t.pnl for t in trades if t.pnl > 0)
    gross_loss = abs(sum(t.pnl for t in trades if t.pnl < 0))
    if gross_loss == 0:
        return float("inf") if gross_profit > 0 else 0.0
    return gross_profit / gross_loss


def max_drawdown(equity_curve: pd.Series) -> float:
    if equity_curve is None or equity_curve.empty:
        return 0.0
    peak = equity_curve.cummax()
    drawdown = (equity_curve - peak) / peak
    return float(abs(drawdown.min()))


def expectancy(trades: list[BacktestTrade]) -> float:
    if not trades:
        return 0.0
    return sum(t.pnl for t in trades) / len(trades)


def sharpe(equity_curve: pd.Series, periods_per_year: int = 252) -> float:
    if equity_curve is None or len(equity_curve) < 2:
        return 0.0
    returns = equity_curve.pct_change().dropna()
    if returns.empty or returns.std() == 0:
        return 0.0
    return float(returns.mean() / returns.std() * math.sqrt(periods_per_year))


def summarize(trades: list[BacktestTrade], equity_curve: pd.Series) -> dict[str, float]:
    return {
        "total_trades": len(trades),
        "win_rate": win_rate(trades),
        "profit_factor": profit_factor(trades),
        "max_drawdown": max_drawdown(equity_curve),
        "expectancy": expectancy(trades),
        "sharpe": sharpe(equity_curve),
        "total_pnl": sum(t.pnl for t in trades),
        "avg_holding_days": sum(t.holding_days for t in trades) / len(trades) if trades else 0.0,
    }
````

## File: backtest/reports.py
````python
"""Backtest report generation."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from backtest.engine import BacktestResult
from backtest.metrics import summarize

OUTPUT_DIR = Path(__file__).parent / "output"


def print_summary(result: BacktestResult) -> None:
    stats = summarize(result.trades, result.equity_curve)
    print("=" * 60)
    print("BACKTEST SUMMARY")
    print("=" * 60)
    print(f"Initial capital:  {result.initial_capital:,.2f}")
    print(f"Final equity:     {float(result.equity_curve.iloc[-1]) if not result.equity_curve.empty else result.initial_capital:,.2f}")
    print(f"Total trades:     {stats['total_trades']}")
    print(f"Win rate:         {stats['win_rate']:.1%}")
    print(f"Profit factor:    {stats['profit_factor']:.2f}")
    print(f"Expectancy:       {stats['expectancy']:,.2f}")
    print(f"Max drawdown:     {stats['max_drawdown']:.1%}")
    print(f"Sharpe ratio:     {stats['sharpe']:.2f}")
    print(f"Avg holding days: {stats['avg_holding_days']:.1f}")
    print("=" * 60)


def save_report(result: BacktestResult, output_dir: Path | None = None) -> tuple[Path, Path]:
    """Save equity curve PNG and trades CSV."""
    out = output_dir or OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)

    trades_path = out / "trades.csv"
    rows = [
        {
            "symbol": t.symbol,
            "direction": t.direction,
            "pattern": t.pattern,
            "entry_date": t.entry_date,
            "exit_date": t.exit_date,
            "entry_price": t.entry_price,
            "exit_price": t.exit_price,
            "stop": t.stop,
            "target": t.target,
            "shares": t.shares,
            "pnl": t.pnl,
            "pnl_pct": t.pnl_pct,
            "exit_reason": t.exit_reason,
            "holding_days": t.holding_days,
        }
        for t in result.trades
    ]
    pd.DataFrame(rows).to_csv(trades_path, index=False)

    equity_path = out / "equity_curve.png"
    if not result.equity_curve.empty:
        fig, ax = plt.subplots(figsize=(10, 5))
        result.equity_curve.plot(ax=ax, title="Equity Curve")
        ax.set_ylabel("Equity")
        ax.grid(True, alpha=0.3)
        fig.tight_layout()
        fig.savefig(equity_path)
        plt.close(fig)
    else:
        equity_path.write_bytes(b"")

    return equity_path, trades_path
````

## File: backtest/run.py
````python
"""Backtest CLI entry point."""

from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

# Allow `python backtest/run.py` without installing the package
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from config import load_strategy, load_universe
from data.loader import load_ohlcv

from backtest.engine import run_backtest
from backtest.reports import print_summary, save_report


def main() -> None:
    parser = argparse.ArgumentParser(description="Run strategy backtest")
    parser.add_argument("--start", required=True, help="Start date YYYY-MM-DD")
    parser.add_argument("--end", required=True, help="End date YYYY-MM-DD")
    parser.add_argument("--symbols", nargs="*", help="Optional symbol list (default: universe)")
    args = parser.parse_args()

    cfg = load_strategy()
    symbols = args.symbols or load_universe()
    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end)

    result = run_backtest(symbols, start, end, cfg, loader=load_ohlcv)
    print_summary(result)
    equity_path, trades_path = save_report(result)
    print(f"Equity curve saved to {equity_path}")
    print(f"Trades log saved to {trades_path}")


if __name__ == "__main__":
    main()
````

## File: config/__init__.py
````python
"""Strategy configuration loader."""

from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).parent
STRATEGY_PATH = CONFIG_DIR / "strategy.yaml"
NIFTY50_PATH = CONFIG_DIR / "nifty50.csv"


def load_strategy(path: Path | None = None) -> dict:
    with open(path or STRATEGY_PATH) as f:
        return yaml.safe_load(f)


def load_universe(path: Path | None = None) -> list[str]:
    import pandas as pd

    df = pd.read_csv(path or NIFTY50_PATH)
    return df["symbol"].tolist()
````

## File: config/nifty50.csv
````
symbol
ADANIENT
ADANIPORTS
APOLLOHOSP
ASIANPAINT
AXISBANK
BAJAJ-AUTO
BAJFINANCE
BAJAJFINSV
BEL
BHARTIARTL
CIPLA
COALINDIA
DRREDDY
EICHERMOT
ETERNAL
GRASIM
HCLTECH
HDFCBANK
HDFCLIFE
HINDALCO
HINDUNILVR
ICICIBANK
ITC
INFY
INDIGO
JSWSTEEL
JIOFIN
KOTAKBANK
LT
M&M
MARUTI
MAXHEALTH
NTPC
NESTLEIND
ONGC
POWERGRID
RELIANCE
SBILIFE
SHRIRAMFIN
SBIN
SUNPHARMA
TCS
TATACONSUM
TMPV
TATASTEEL
TECHM
TITAN
TRENT
ULTRACEMCO
WIPRO
````

## File: data/adapters/__init__.py
````python
from data.adapters.yfinance_loader import YFinanceLoader

__all__ = ["YFinanceLoader"]
````

## File: data/adapters/yfinance_loader.py
````python
"""Yahoo Finance data adapter for NSE symbols."""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import yfinance as yf

from data.normalizer import normalize_ohlcv


class YFinanceLoader:
    """Fetch daily OHLCV from Yahoo Finance."""

    def __init__(self, symbol_suffix: str = ".NS") -> None:
        self.symbol_suffix = symbol_suffix

    def _to_yahoo_symbol(self, symbol: str) -> str:
        if symbol.endswith(self.symbol_suffix):
            return symbol
        return f"{symbol}{self.symbol_suffix}"

    def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        yahoo_symbol = self._to_yahoo_symbol(symbol)
        # yfinance end date is exclusive — add one day
        end_exclusive = end + timedelta(days=1)

        ticker = yf.Ticker(yahoo_symbol)
        df = ticker.history(start=start.isoformat(), end=end_exclusive.isoformat(), auto_adjust=True)

        if df is None or df.empty:
            return normalize_ohlcv(pd.DataFrame(), symbol=symbol)

        return normalize_ohlcv(df, symbol=symbol)
````

## File: data/cache.py
````python
"""Local parquet cache for OHLCV data."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from data.normalizer import normalize_ohlcv, slice_date_range


class OHLCVCache:
    """Per-symbol parquet cache with fetch metadata."""

    def __init__(self, cache_dir: Path | str) -> None:
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _parquet_path(self, symbol: str) -> Path:
        safe = symbol.replace("/", "_").replace(".", "_")
        return self.cache_dir / f"{safe}.parquet"

    def _meta_path(self, symbol: str) -> Path:
        safe = symbol.replace("/", "_").replace(".", "_")
        return self.cache_dir / f"{safe}.meta.json"

    def read(self, symbol: str) -> pd.DataFrame | None:
        path = self._parquet_path(symbol)
        if not path.exists():
            return None
        df = pd.read_parquet(path)
        if not isinstance(df.index, pd.DatetimeIndex):
            df.index = pd.to_datetime(df.index)
        return normalize_ohlcv(df, symbol=symbol)

    def read_range(self, symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame | None:
        df = self.read(symbol)
        if df is None or df.empty:
            return None
        return slice_date_range(df, start, end)

    def write(self, symbol: str, df: pd.DataFrame, source: str = "unknown") -> None:
        normalized = normalize_ohlcv(df, symbol=symbol)
        normalized.to_parquet(self._parquet_path(symbol))
        meta = {
            "symbol": symbol,
            "source": source,
            "rows": len(normalized),
            "start": normalized.index.min().isoformat() if not normalized.empty else None,
            "end": normalized.index.max().isoformat() if not normalized.empty else None,
            "data_timestamp": datetime.now(timezone.utc).isoformat(),
        }
        self._meta_path(symbol).write_text(json.dumps(meta, indent=2))

    def merge_and_write(self, symbol: str, new_df: pd.DataFrame, source: str = "unknown") -> pd.DataFrame:
        """Merge new data with existing cache and persist."""
        existing = self.read(symbol)
        new_normalized = normalize_ohlcv(new_df, symbol=symbol)

        if existing is None or existing.empty:
            merged = new_normalized
        else:
            merged = pd.concat([existing, new_normalized])
            merged = merged[~merged.index.duplicated(keep="last")].sort_index()

        self.write(symbol, merged, source=source)
        return merged

    def metadata(self, symbol: str) -> dict | None:
        path = self._meta_path(symbol)
        if not path.exists():
            return None
        return json.loads(path.read_text())

    def covers_range(self, symbol: str, start: pd.Timestamp, end: pd.Timestamp) -> bool:
        df = self.read(symbol)
        if df is None or df.empty:
            return False
        return df.index.min() <= start.normalize() and df.index.max() >= end.normalize()
````

## File: docs/TA-reference.md
````markdown
# TA Methodology Reference

The strategy rules in `config/strategy.yaml` are derived from:

**Zerodha Varsity — Module 2: Technical Analysis**

Canonical source file: `/Users/rparthas/git/DigitalBrain/0.Inbox/TA.md`

## Key chapters

| Chapter | Topic | Used in |
|---------|-------|---------|
| 5–8 | Candlestick patterns | `patterns/single_candle.py`, `patterns/multi_candle.py` |
| 11 | Support & Resistance | `patterns/support_resistance.py` |
| 16–17 | Dow Theory | `patterns/dow.py` |
| 18 | Risk/Reward + Grand Checklist | `strategy/qualification.py`, `strategy/risk.py` |
| 19 | Scanning methodology | `strategy/scanner.py` |

## Scanning checklist (Ch. 19)

1. Recognizable candlestick pattern (last 3–4 candles)
2. Prior trend validation (bullish → downtrend; bearish → uptrend; Marubozu exempt)
3. Volume ≥ 10-day average
4. S/R exists and aligns with pattern stop (within 4%)
5. Dow patterns (double/triple top/bottom, flags, range breakout)
6. R:R ≥ 1.5
7. MACD + RSI confirmatory (position size adjustment only)
````

## File: indicators/macd.py
````python
"""MACD indicator and signal classification."""

from __future__ import annotations

import pandas as pd


def compute_macd(
    series: pd.Series,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> pd.DataFrame:
    ema_fast = series.ewm(span=fast, adjust=False).mean()
    ema_slow = series.ewm(span=slow, adjust=False).mean()
    macd_line = ema_fast - ema_slow
    signal_line = macd_line.ewm(span=signal, adjust=False).mean()
    histogram = macd_line - signal_line
    return pd.DataFrame({"macd": macd_line, "signal": signal_line, "histogram": histogram})


def macd_signal(df: pd.DataFrame) -> str:
    """Classify latest MACD vs signal line."""
    if "macd" not in df.columns or "signal" not in df.columns:
        raise ValueError("DataFrame must include macd and signal columns")
    if df.empty or pd.isna(df["macd"].iloc[-1]) or pd.isna(df["signal"].iloc[-1]):
        return "neutral"

    macd_val = float(df["macd"].iloc[-1])
    signal_val = float(df["signal"].iloc[-1])
    if macd_val > signal_val:
        return "bullish"
    if macd_val < signal_val:
        return "bearish"
    return "neutral"
````

## File: indicators/moving_average.py
````python
"""Simple and exponential moving averages."""

from __future__ import annotations

import pandas as pd


def add_sma(df: pd.DataFrame, period: int, column: str = "close", name: str | None = None) -> pd.DataFrame:
    out = df.copy()
    col_name = name or f"sma_{period}"
    out[col_name] = out[column].rolling(period).mean()
    return out


def add_ema(df: pd.DataFrame, period: int, column: str = "close", name: str | None = None) -> pd.DataFrame:
    out = df.copy()
    col_name = name or f"ema_{period}"
    out[col_name] = out[column].ewm(span=period, adjust=False).mean()
    return out
````

## File: indicators/rsi.py
````python
"""Relative Strength Index."""

from __future__ import annotations

import pandas as pd


def compute_rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss
    return 100 - (100 / (1 + rs))
````

## File: llm/prompts.py
````python
"""Prompt templates for the OpenAI analyst layer."""

from __future__ import annotations

from models.trade import TradePlan

SYSTEM_PROMPT = """You are a trading analyst assistant for a deterministic EOD swing-trading engine.

Your job is to explain a pre-computed trade plan in plain language. You must NOT alter,
recalculate, or invent any numeric values.

Rules:
1. Every price, ratio, share count, and indicator reading must match the input exactly.
2. Do not introduce new numbers that are not present in the input JSON.
3. Do not give buy/sell advice beyond describing the supplied plan.
4. Structure the response with these sections:
   - Thesis
   - Evidence
   - Risks
   - Invalidation
   - Summary
5. If a field is null in the input, say it was not provided — do not guess a value.
"""


def build_user_message(plan: TradePlan) -> str:
    payload = plan.model_dump(mode="json")
    return (
        "Explain the following trade plan. Repeat all numeric fields exactly as given.\n\n"
        f"{payload}"
    )
````

## File: models/__init__.py
````python
from models.market import DataLoader, OHLCVBar, OHLCVSeries
from models.trade import (
    Decision,
    Direction,
    GateResult,
    GateType,
    PatternResult,
    RejectionReason,
    ScanResult,
    TradeAnalysis,
    TradePlan,
)

__all__ = [
    "DataLoader",
    "OHLCVBar",
    "OHLCVSeries",
    "Decision",
    "Direction",
    "GateResult",
    "GateType",
    "PatternResult",
    "RejectionReason",
    "ScanResult",
    "TradeAnalysis",
    "TradePlan",
]
````

## File: models/market.py
````python
"""Market data schemas."""

from __future__ import annotations

from datetime import date
from typing import Protocol

import pandas as pd
from pydantic import BaseModel, Field


class OHLCVBar(BaseModel):
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float


class OHLCVSeries(BaseModel):
    symbol: str
    bars: list[OHLCVBar] = Field(default_factory=list)

    def to_dataframe(self) -> pd.DataFrame:
        if not self.bars:
            return pd.DataFrame(columns=["date", "open", "high", "low", "close", "volume"])
        df = pd.DataFrame([b.model_dump() for b in self.bars])
        df["date"] = pd.to_datetime(df["date"])
        return df.set_index("date").sort_index()


class DataLoader(Protocol):
    """Pluggable market data interface — implement for yfinance, NSE, Kite, etc."""

    def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        """Return DataFrame with columns: open, high, low, close, volume (date index)."""
        ...
````

## File: models/trade.py
````python
"""Trade analysis and plan schemas — the contract between engine and UI/LLM."""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Direction(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    NEUTRAL = "NEUTRAL"


class GateType(str, Enum):
    MANDATORY = "mandatory"
    CONFIRMATORY = "confirmatory"


class Decision(str, Enum):
    TRADE = "TRADE"
    NO_TRADE = "NO_TRADE"


class GateResult(BaseModel):
    gate: str
    gate_type: GateType
    passed: bool
    value: Any = None
    threshold: Any = None
    message: str = ""


class PatternResult(BaseModel):
    pattern: str
    direction: Direction
    strength: float = Field(ge=0.0, le=1.0)
    candle_index: int
    entry_reference: float
    stop_reference: float
    validation: dict[str, float] = Field(default_factory=dict)


class RejectionReason(BaseModel):
    symbol: str
    pattern: str | None = None
    failed_gate: str
    message: str
    gate_results: list[GateResult] = Field(default_factory=list)


class TradePlan(BaseModel):
    symbol: str
    direction: Direction
    pattern: str
    prior_trend: str
    entry: float
    stop: float
    target: float
    rr: float
    volume_ratio: float
    support: float | None = None
    resistance: float | None = None
    shares: int
    holding_period_days: tuple[int, int] = (3, 10)
    macd: str | None = None
    rsi: float | None = None
    decision: Decision = Decision.TRADE
    strategy_version: str = "1.0.0"
    data_timestamp: datetime | None = None
    scan_date: date | None = None


class TradeAnalysis(BaseModel):
    symbol: str
    scan_date: date
    decision: Decision
    pattern: PatternResult | None = None
    gate_results: list[GateResult] = Field(default_factory=list)
    trade_plan: TradePlan | None = None
    rejection: RejectionReason | None = None


class ScanResult(BaseModel):
    scan_date: date
    universe: str
    candidates: int = 0
    qualified: list[TradePlan] = Field(default_factory=list)
    rejected: list[RejectionReason] = Field(default_factory=list)
    no_pattern: list[str] = Field(default_factory=list)
    strategy_version: str = "1.0.0"
    data_timestamp: datetime | None = None
````

## File: pages/1_Dashboard.py
````python
"""Dashboard — market status and today's scan summary."""

from datetime import date

import streamlit as st

from config import load_strategy
from strategy.scanner import scan_universe
from ui.display import scan_result_rows

st.header("Dashboard")
st.caption("End-of-day swing scan overview for the NIFTY 50 universe.")

cfg = load_strategy()
today = date.today()

with st.container(border=True):
    st.subheader("Market status")
    st.info(
        "Market status feed is not connected yet. "
        "Use the scanner for a historical or latest available EOD scan date."
    )
    st.metric("Strategy version", cfg.get("version", "unknown"))
    st.metric("Universe", cfg.get("universe", {}).get("type", "nifty50"))

st.subheader("Today's scan summary")


@st.cache_data(show_spinner="Running daily scan…")
def cached_scan(scan_date: date):
    return scan_universe(scan_date)


if st.button("Refresh scan", icon=":material/refresh:"):
    cached_scan.clear()

scan = cached_scan(today)

summary_cols = st.columns(4)
summary_cols[0].metric("Candidates", scan.candidates)
summary_cols[1].metric("Qualified", len(scan.qualified))
summary_cols[2].metric("Rejected", len(scan.rejected))
summary_cols[3].metric("No pattern", len(scan.no_pattern))

if scan.qualified:
    st.success(f"{len(scan.qualified)} qualified trade(s) on {scan.scan_date}.")
    st.dataframe(scan_result_rows(scan), width="stretch", hide_index=True)
elif scan.rejected or scan.no_pattern:
    st.warning(f"No qualified trades on {scan.scan_date}.")
else:
    st.info("Run a scan to populate results.")

if scan.rejected:
    with st.expander("Rejection summary"):
        rejection_counts: dict[str, int] = {}
        for rejection in scan.rejected:
            rejection_counts[rejection.failed_gate] = rejection_counts.get(rejection.failed_gate, 0) + 1
        for gate, count in sorted(rejection_counts.items(), key=lambda item: item[1], reverse=True):
            st.write(f"- **{gate}**: {count}")
````

## File: pages/4_Backtest.py
````python
"""Backtest results page."""

from dataclasses import asdict
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from backtest.engine import run_backtest
from backtest.metrics import summarize
from backtest.reports import OUTPUT_DIR, save_report
from config import load_strategy, load_universe

st.header("Backtest")
st.caption("Walk-forward validation over the configured universe and date range.")

cfg = load_strategy()
symbols = load_universe()

default_end = date.today()
default_start = default_end - timedelta(days=365 * 2)

col_start, col_end = st.columns(2)
with col_start:
    start_date = st.date_input("Start date", value=default_start, max_value=default_end)
with col_end:
    end_date = st.date_input("End date", value=default_end, max_value=default_end)

if start_date > end_date:
    st.error("Start date must be on or before end date.")
    st.stop()

if st.button("Run backtest", type="primary", icon=":material/play_arrow:"):
    with st.spinner("Running backtest…"):
        result = run_backtest(symbols, start_date, end_date, cfg)
        save_report(result)

    metrics = summarize(result.trades, result.equity_curve)

    st.subheader("Performance metrics")
    metric_items = list(metrics.items())
    metric_cols = st.columns(min(4, len(metric_items) or 1))
    for index, (name, value) in enumerate(metric_items):
        label = name.replace("_", " ").title()
        if isinstance(value, float):
            if name in {"win_rate", "max_drawdown"}:
                metric_cols[index % len(metric_cols)].metric(label, f"{value:.1%}")
            else:
                metric_cols[index % len(metric_cols)].metric(label, f"{value:.2f}")
        else:
            metric_cols[index % len(metric_cols)].metric(label, str(value))

    if not result.equity_curve.empty:
        st.subheader("Equity curve")
        st.line_chart(result.equity_curve.to_frame("equity"), width="stretch")

    if result.trades:
        st.subheader("Trade log")
        st.dataframe(pd.DataFrame([asdict(trade) for trade in result.trades]), width="stretch", hide_index=True)

    st.caption(f"Reports saved to `{OUTPUT_DIR}`")
````

## File: paper/__init__.py
````python
"""Paper trading — simulated positions stored in the journal."""

from paper.positions import (
    close_paper_entry,
    open_paper_from_plan,
    paper_open_entries,
    refresh_paper_entries,
    split_journal_entries,
)

__all__ = [
    "close_paper_entry",
    "open_paper_from_plan",
    "paper_open_entries",
    "refresh_paper_entries",
    "split_journal_entries",
]
````

## File: paper/positions.py
````python
"""Paper positions persisted in the local trade journal."""

from __future__ import annotations

import uuid
from datetime import date, datetime, timedelta
from typing import Any

import pandas as pd

from config import load_strategy
from data.loader import get_loader
from models.trade import TradePlan
from strategy.exit_rules import calc_pnl, check_bar_exit
from ui.journal import save_journal

PAPER_TYPE = "paper"
MANUAL_TYPE = "manual"


def split_journal_entries(entries: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    paper = [e for e in entries if e.get("type") == PAPER_TYPE]
    manual = [e for e in entries if e.get("type") != PAPER_TYPE]
    return paper, manual


def paper_open_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    paper, _ = split_journal_entries(entries)
    return [e for e in paper if e.get("status") == "open"]


def _max_holding_days(plan: TradePlan, cfg: dict | None = None) -> int:
    if plan.holding_period_days:
        return int(plan.holding_period_days[1])
    cfg = cfg or load_strategy()
    holding_cfg = cfg.get("timeframe", {}).get("holding_period_days", [3, 10])
    if isinstance(holding_cfg, list) and len(holding_cfg) >= 2:
        return int(holding_cfg[1])
    return 10


def _outcome_from_pnl(pnl: float) -> str:
    if pnl > 0:
        return "Win"
    if pnl < 0:
        return "Loss"
    return "Breakeven"


def open_paper_from_plan(
    entries: list[dict[str, Any]],
    plan: TradePlan,
    *,
    cfg: dict | None = None,
    notes: str = "",
) -> tuple[list[dict[str, Any]], str | None]:
    """Append an open paper position. Returns updated entries and an error message if blocked."""
    cfg = cfg or load_strategy()
    max_positions = int(cfg.get("risk", {}).get("max_open_positions", 5))
    open_now = paper_open_entries(entries)
    if len(open_now) >= max_positions:
        return entries, f"Already at max open paper positions ({max_positions})."
    if any(e["symbol"] == plan.symbol and e.get("status") == "open" for e in entries if e.get("type") == PAPER_TYPE):
        return entries, f"{plan.symbol} already has an open paper position."

    entry_date = plan.scan_date or date.today()
    holding_days = _max_holding_days(plan, cfg)
    payload: dict[str, Any] = {
        "id": str(uuid.uuid4()),
        "type": PAPER_TYPE,
        "status": "open",
        "symbol": plan.symbol,
        "trade_date": entry_date.isoformat(),
        "direction": plan.direction.value,
        "entry": float(plan.entry),
        "stop": float(plan.stop),
        "target": float(plan.target),
        "shares": int(plan.shares) if plan.shares > 0 else 1,
        "pattern": plan.pattern,
        "prior_trend": plan.prior_trend,
        "rr": float(plan.rr),
        "scan_date": entry_date.isoformat(),
        "max_holding_days": holding_days,
        "notes": notes.strip(),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    updated = [payload, *entries]
    save_journal(updated)
    return updated, None


def _max_exit_ts(entry: dict[str, Any]) -> pd.Timestamp:
    entry_date = date.fromisoformat(entry["trade_date"])
    days = int(entry.get("max_holding_days", 10))
    return pd.Timestamp(entry_date) + pd.Timedelta(days=days)


def _bars_from_entry(symbol: str, entry_date: date, end: date, loader) -> pd.DataFrame:
    start = entry_date - timedelta(days=5)
    df = loader.load_ohlcv(symbol, start, end)
    if df is None or df.empty:
        return pd.DataFrame()
    return df.sort_index()


def _advance_open_entry(entry: dict[str, Any], loader, as_of: date) -> dict[str, Any]:
    entry_date = date.fromisoformat(entry["trade_date"])
    df = _bars_from_entry(entry["symbol"], entry_date, as_of, loader)
    if df.empty:
        return entry

    direction = entry["direction"]
    stop = float(entry["stop"])
    target = float(entry["target"])
    shares = int(entry["shares"])
    entry_price = float(entry["entry"])
    max_exit = _max_exit_ts(entry)

    for ts in df.index:
        bar_date = ts.date() if hasattr(ts, "date") else ts
        if bar_date < entry_date:
            continue
        bar = df.loc[ts]
        exit_price, reason = check_bar_exit(direction, stop, target, max_exit, bar, bar_date)
        if exit_price is None:
            continue
        pnl = calc_pnl(direction, entry_price, exit_price, shares)
        closed = dict(entry)
        closed["status"] = "closed"
        closed["exit_date"] = bar_date.isoformat()
        closed["exit_price"] = float(exit_price)
        closed["exit_reason"] = reason
        closed["pnl"] = round(pnl, 2)
        closed["pnl_pct"] = round(pnl / (entry_price * shares) * 100, 2) if shares else 0.0
        closed["outcome"] = _outcome_from_pnl(pnl)
        closed["closed_at"] = datetime.now().isoformat(timespec="seconds")
        return closed

    mark = float(df.iloc[-1]["close"])
    marked = dict(entry)
    marked["mark_price"] = mark
    marked["unrealized_pnl"] = round(calc_pnl(direction, entry_price, mark, shares), 2)
    marked["marked_at"] = as_of.isoformat()
    return marked


def refresh_paper_entries(
    entries: list[dict[str, Any]],
    *,
    as_of: date | None = None,
    loader=None,
) -> list[dict[str, Any]]:
    """Update open paper trades using EOD bars (stop, target, max holding)."""
    as_of = as_of or date.today()
    loader = loader or get_loader()
    updated: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get("type") != PAPER_TYPE or entry.get("status") != "open":
            updated.append(entry)
            continue
        updated.append(_advance_open_entry(entry, loader, as_of))
    save_journal(updated)
    return updated


def close_paper_entry(
    entries: list[dict[str, Any]],
    entry_id: str,
    *,
    exit_price: float,
    reason: str = "manual",
    exit_date: date | None = None,
) -> list[dict[str, Any]]:
    exit_day = exit_date or date.today()
    updated: list[dict[str, Any]] = []
    for entry in entries:
        if entry.get("id") != entry_id:
            updated.append(entry)
            continue
        if entry.get("type") != PAPER_TYPE or entry.get("status") != "open":
            updated.append(entry)
            continue
        direction = entry["direction"]
        entry_price = float(entry["entry"])
        shares = int(entry["shares"])
        pnl = calc_pnl(direction, entry_price, exit_price, shares)
        closed = dict(entry)
        closed["status"] = "closed"
        closed["exit_date"] = exit_day.isoformat()
        closed["exit_price"] = float(exit_price)
        closed["exit_reason"] = reason
        closed["pnl"] = round(pnl, 2)
        closed["pnl_pct"] = round(pnl / (entry_price * shares) * 100, 2) if shares else 0.0
        closed["outcome"] = _outcome_from_pnl(pnl)
        closed["closed_at"] = datetime.now().isoformat(timespec="seconds")
        updated.append(closed)
    save_journal(updated)
    return updated
````

## File: patterns/candle_utils.py
````python
"""Shared candle geometry helpers."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _row(candle: pd.Series | dict[str, Any]) -> dict[str, float]:
    if isinstance(candle, pd.Series):
        return {
            "open": float(candle["open"]),
            "high": float(candle["high"]),
            "low": float(candle["low"]),
            "close": float(candle["close"]),
        }
    return {
        "open": float(candle["open"]),
        "high": float(candle["high"]),
        "low": float(candle["low"]),
        "close": float(candle["close"]),
    }


def candle_range(candle: pd.Series | dict[str, Any]) -> float:
    c = _row(candle)
    return c["high"] - c["low"]


def body_size(candle: pd.Series | dict[str, Any]) -> float:
    c = _row(candle)
    return abs(c["close"] - c["open"])


def body_ratio(candle: pd.Series | dict[str, Any]) -> float:
    r = candle_range(candle)
    return body_size(candle) / r if r > 0 else 0.0


def upper_shadow(candle: pd.Series | dict[str, Any]) -> float:
    c = _row(candle)
    return c["high"] - max(c["open"], c["close"])


def lower_shadow(candle: pd.Series | dict[str, Any]) -> float:
    c = _row(candle)
    return min(c["open"], c["close"]) - c["low"]


def upper_shadow_ratio(candle: pd.Series | dict[str, Any]) -> float:
    r = candle_range(candle)
    return upper_shadow(candle) / r if r > 0 else 0.0


def lower_shadow_ratio(candle: pd.Series | dict[str, Any]) -> float:
    r = candle_range(candle)
    return lower_shadow(candle) / r if r > 0 else 0.0


def range_pct(candle: pd.Series | dict[str, Any]) -> float:
    c = _row(candle)
    if c["close"] == 0:
        return 0.0
    return (c["high"] - c["low"]) / c["close"] * 100.0


def is_bullish(candle: pd.Series | dict[str, Any]) -> bool:
    c = _row(candle)
    return c["close"] > c["open"]


def is_bearish(candle: pd.Series | dict[str, Any]) -> bool:
    c = _row(candle)
    return c["close"] < c["open"]


def shadow_to_body_ratio(candle: pd.Series | dict[str, Any], side: str) -> float:
    body = body_size(candle)
    if body == 0:
        return float("inf")
    shadow = upper_shadow(candle) if side == "upper" else lower_shadow(candle)
    return shadow / body
````

## File: patterns/detect.py
````python
"""Unified pattern detection entry point."""

from __future__ import annotations

from typing import Any

import pandas as pd

from models.trade import Direction, PatternResult
from patterns.multi_candle import detect_multi_patterns
from patterns.single_candle import detect_single_patterns


def _standalone_allowed(pattern: str, cfg: dict[str, Any]) -> bool:
    pattern_cfg = cfg.get("patterns", {}).get(pattern, {})
    if pattern_cfg.get("direction") == "NEUTRAL":
        return bool(pattern_cfg.get("standalone_trade", False))
    return True


def detect_best_pattern(df: pd.DataFrame, cfg: dict[str, Any]) -> PatternResult | None:
    """Try multi-candle patterns first, then single-candle; skip neutral standalones."""
    multi = detect_multi_patterns(df, cfg)
    if multi is not None and multi.direction != Direction.NEUTRAL:
        return multi

    single = detect_single_patterns(df, cfg)
    if single is None:
        return None
    if single.direction == Direction.NEUTRAL and not _standalone_allowed(single.pattern, cfg):
        return None
    return single
````

## File: patterns/dow.py
````python
"""Dow Theory pattern evidence (confirmatory only)."""

from __future__ import annotations

import pandas as pd


def _local_extrema(series: pd.Series, kind: str) -> list[tuple[int, float]]:
    points: list[tuple[int, float]] = []
    values = series.tolist()
    for i in range(2, len(values) - 2):
        window = values[i - 2 : i + 3]
        center = values[i]
        if kind == "high" and center == max(window):
            points.append((i, float(center)))
        if kind == "low" and center == min(window):
            points.append((i, float(center)))
    return points


def detect_dow_patterns(df: pd.DataFrame) -> list[str]:
    """Return evidence tags for Dow-style structures in recent price action."""
    if len(df) < 20:
        return []

    window = df.iloc[-60:] if len(df) >= 60 else df
    evidence: list[str] = []
    highs = _local_extrema(window["high"], "high")
    lows = _local_extrema(window["low"], "low")

    if len(highs) >= 2:
        (_, h1), (_, h2) = highs[-2], highs[-1]
        if h1 > 0 and abs(h2 - h1) / h1 <= 0.02:
            evidence.append("double_top")

    if len(lows) >= 2:
        (_, l1), (_, l2) = lows[-2], lows[-1]
        if l1 > 0 and abs(l2 - l1) / l1 <= 0.02:
            evidence.append("double_bottom")

    closes = window["close"]
    first_third = closes.iloc[: len(closes) // 3]
    last_third = closes.iloc[-len(closes) // 3 :]
    if len(first_third) >= 2 and len(last_third) >= 2:
        first_move = (first_third.iloc[-1] - first_third.iloc[0]) / first_third.iloc[0]
        consolidation = last_third.max() - last_third.min()
        if abs(first_move) >= 0.05 and consolidation / closes.iloc[-1] <= 0.03:
            evidence.append("flag")

    range_high = window["high"].iloc[:-5].max()
    range_low = window["low"].iloc[:-5].min()
    latest_close = float(window["close"].iloc[-1])
    if range_high > range_low:
        if latest_close > range_high * 1.01:
            evidence.append("range_breakout")
        elif latest_close < range_low * 0.99:
            evidence.append("range_breakout")

    return evidence
````

## File: patterns/multi_candle.py
````python
"""Multi-candle pattern detection on the latest 2-3 bars."""

from __future__ import annotations

from typing import Any

import pandas as pd

from models.trade import Direction, PatternResult
from patterns.candle_utils import body_ratio, is_bearish, is_bullish
from patterns.single_candle import _detect_neutral_shapes, _global_range_ok
from patterns.trend import detect_prior_trend


def _body_bounds(candle: pd.Series) -> tuple[float, float]:
    return (float(min(candle["open"], candle["close"])), float(max(candle["open"], candle["close"])))


def _engulf_pct(p1: pd.Series, p2: pd.Series) -> float:
    p1_body = abs(p1["close"] - p1["open"])
    if p1_body == 0:
        return 0.0
    if is_bearish(p1) and is_bullish(p2):
        recovery = p2["close"] - p1["close"]
    elif is_bullish(p1) and is_bearish(p2):
        recovery = p1["close"] - p2["close"]
    else:
        return 0.0
    return max(0.0, recovery / p1_body * 100.0)


def _make_multi_result(
    pattern: str,
    direction: Direction,
    strength: float,
    df: pd.DataFrame,
    candle_index: int,
    entry: float,
    stop: float,
    validation: dict[str, float],
) -> PatternResult:
    return PatternResult(
        pattern=pattern,
        direction=direction,
        strength=min(max(strength, 0.0), 1.0),
        candle_index=candle_index,
        entry_reference=entry,
        stop_reference=stop,
        validation=validation,
    )


def _two_candle_patterns(p1: pd.Series, p2: pd.Series, cfg: dict[str, Any], trend: str) -> PatternResult | None:
    patterns = cfg["patterns"]
    p1_lo, p1_hi = _body_bounds(p1)
    p2_lo, p2_hi = _body_bounds(p2)
    engulf = p2_lo <= p1_lo and p2_hi >= p1_hi
    inside = p2_hi <= p1_hi and p2_lo >= p1_lo
    midpoint = (p1["open"] + p1["close"]) / 2.0
    engulf_pct = _engulf_pct(p1, p2)

    checks: list[tuple[str, Direction, str, bool, float, float]] = []

    if trend == "downtrend" and is_bearish(p1) and is_bullish(p2) and engulf:
        checks.append(
            (
                "bullish_engulfing",
                Direction.LONG,
                "min_low_p1_p2",
                True,
                float(p2["close"]),
                float(min(p1["low"], p2["low"])),
            )
        )
    if trend == "uptrend" and is_bullish(p1) and is_bearish(p2) and engulf:
        checks.append(
            (
                "bearish_engulfing",
                Direction.SHORT,
                "max_high_p1_p2",
                True,
                float(p2["close"]),
                float(max(p1["high"], p2["high"])),
            )
        )
    if trend == "downtrend" and is_bearish(p1) and is_bullish(p2) and inside:
        checks.append(
            (
                "bullish_harami",
                Direction.LONG,
                "min_low_p1_p2",
                True,
                float(p2["close"]),
                float(min(p1["low"], p2["low"])),
            )
        )
    if trend == "uptrend" and is_bullish(p1) and is_bearish(p2) and inside:
        checks.append(
            (
                "bearish_harami",
                Direction.SHORT,
                "max_high_p1_p2",
                True,
                float(p2["close"]),
                float(max(p1["high"], p2["high"])),
            )
        )

    piercing_cfg = patterns["piercing_pattern"]
    if (
        trend == "downtrend"
        and is_bearish(p1)
        and is_bullish(p2)
        and p2["open"] < p1["close"]
        and p2["close"] > midpoint
        and piercing_cfg["p2_engulf_pct_min"] <= engulf_pct <= piercing_cfg["p2_engulf_pct_max"]
    ):
        checks.append(
            (
                "piercing_pattern",
                Direction.LONG,
                "pattern_low",
                True,
                float(p2["close"]),
                float(min(p1["low"], p2["low"])),
            )
        )

    dark_cfg = patterns["dark_cloud_cover"]
    if (
        trend == "uptrend"
        and is_bullish(p1)
        and is_bearish(p2)
        and p2["open"] > p1["close"]
        and p2["close"] < midpoint
        and dark_cfg["p2_engulf_pct_min"] <= engulf_pct <= dark_cfg["p2_engulf_pct_max"]
    ):
        checks.append(
            (
                "dark_cloud_cover",
                Direction.SHORT,
                "max_high_p1_p2",
                True,
                float(p2["close"]),
                float(max(p1["high"], p2["high"])),
            )
        )

    results: list[PatternResult] = []
    for pattern, direction, _stop_rule, _, entry, stop in checks:
        strength = 0.75 if "engulfing" in pattern or "harami" in pattern else engulf_pct / 100.0
        validation = {"engulf_pct": engulf_pct, "body_engulfed": float(engulf), "body_inside": float(inside)}
        results.append(_make_multi_result(pattern, direction, strength, pd.DataFrame([p2]), -1, entry, stop, validation))
    return max(results, key=lambda r: r.strength) if results else None


def _three_candle_patterns(
    p1: pd.Series, p2: pd.Series, p3: pd.Series, cfg: dict[str, Any], trend: str
) -> PatternResult | None:
    p2_shape = _detect_neutral_shapes(p2, cfg)
    if p2_shape is None or p2_shape.pattern not in cfg["patterns"]["morning_star"]["p2_types"]:
        p2_ok = False
        p2_type = ""
    else:
        p2_ok = True
        p2_type = p2_shape.pattern

    results: list[PatternResult] = []

    if (
        trend == "downtrend"
        and is_bearish(p1)
        and p2_ok
        and p2["high"] < p1["low"]
        and p3["low"] > p2["high"]
        and p3["close"] > p1["open"]
    ):
        stop = float(min(p1["low"], p2["low"], p3["low"]))
        validation = {"p2_type": 1.0 if p2_type == "doji" else 0.5, "gap_down": 1.0, "gap_up": 1.0}
        results.append(
            _make_multi_result(
                "morning_star",
                Direction.LONG,
                0.85,
                pd.DataFrame([p3]),
                -1,
                float(p3["close"]),
                stop,
                validation,
            )
        )

    if (
        trend == "uptrend"
        and is_bullish(p1)
        and p2_ok
        and p2["low"] > p1["high"]
        and p3["high"] < p2["low"]
        and p3["close"] < p1["open"]
    ):
        stop = float(max(p1["high"], p2["high"], p3["high"]))
        validation = {"p2_type": 1.0 if p2_type == "doji" else 0.5, "gap_up": 1.0, "gap_down": 1.0}
        results.append(
            _make_multi_result(
                "evening_star",
                Direction.SHORT,
                0.85,
                pd.DataFrame([p3]),
                -1,
                float(p3["close"]),
                stop,
                validation,
            )
        )

    return max(results, key=lambda r: r.strength) if results else None


def detect_multi_patterns(df: pd.DataFrame, cfg: dict[str, Any]) -> PatternResult | None:
    """Detect the strongest multi-candle pattern ending on the latest bar."""
    if len(df) < 2:
        return None

    if not _global_range_ok(df.iloc[-1], cfg):
        return None

    trend = detect_prior_trend(df)
    candidates: list[PatternResult] = []

    p1, p2 = df.iloc[-2], df.iloc[-1]
    two = _two_candle_patterns(p1, p2, cfg, trend)
    if two is not None:
        candidates.append(two)

    if len(df) >= 3:
        p1, p2, p3 = df.iloc[-3], df.iloc[-2], df.iloc[-1]
        three = _three_candle_patterns(p1, p2, p3, cfg, trend)
        if three is not None:
            candidates.append(three)

    if not candidates:
        return None
    return max(candidates, key=lambda r: r.strength)
````

## File: patterns/single_candle.py
````python
"""Single-candle pattern detection on the latest bar."""

from __future__ import annotations

from typing import Any

import pandas as pd

from models.trade import Direction, PatternResult
from patterns.candle_utils import (
    body_ratio,
    is_bearish,
    is_bullish,
    lower_shadow_ratio,
    range_pct,
    shadow_to_body_ratio,
    upper_shadow_ratio,
)
from patterns.trend import detect_prior_trend


def _global_range_ok(candle: pd.Series, cfg: dict[str, Any]) -> bool:
    rules = cfg.get("global", {}).get("candle_range_pct", {})
    pct = range_pct(candle)
    return rules.get("min", 0.0) <= pct <= rules.get("max", 100.0)


def _prior_trend_ok(pattern_name: str, pattern_cfg: dict[str, Any], trend: str) -> bool:
    required = pattern_cfg.get("prior_trend", "any")
    if required == "any":
        return True
    return trend == required


def _prior_trend_ok_with_cfg(
    pattern_name: str, pattern_cfg: dict[str, Any], trend: str, cfg: dict[str, Any]
) -> bool:
    exceptions = set(cfg.get("global", {}).get("prior_trend", {}).get("exceptions", []))
    if pattern_name in exceptions:
        return True
    return _prior_trend_ok(pattern_name, pattern_cfg, trend)


def _make_result(
    pattern: str,
    direction: Direction,
    strength: float,
    candle: pd.Series,
    entry_key: str,
    stop_key: str,
    validation: dict[str, float],
) -> PatternResult:
    entry = float(candle["close"] if entry_key == "close" else candle[entry_key])
    stop = float(candle["low"] if stop_key == "low" else candle["high"])
    return PatternResult(
        pattern=pattern,
        direction=direction,
        strength=min(max(strength, 0.0), 1.0),
        candle_index=-1,
        entry_reference=entry,
        stop_reference=stop,
        validation=validation,
    )


def _detect_marubozu(candle: pd.Series, cfg: dict[str, Any], trend: str) -> PatternResult | None:
    patterns = cfg["patterns"]
    br = body_ratio(candle)
    usr = upper_shadow_ratio(candle)
    lsr = lower_shadow_ratio(candle)
    validation = {"body_ratio": br, "upper_shadow_ratio": usr, "lower_shadow_ratio": lsr}

    for name, direction in (("bullish_marubozu", Direction.LONG), ("bearish_marubozu", Direction.SHORT)):
        pcfg = patterns[name]
        if not _prior_trend_ok_with_cfg(name, pcfg, trend, cfg):
            continue
        bullish_ok = direction == Direction.LONG and is_bullish(candle)
        bearish_ok = direction == Direction.SHORT and is_bearish(candle)
        if not (bullish_ok or bearish_ok):
            continue
        if (
            br >= pcfg["min_body_ratio"]
            and usr <= pcfg["upper_shadow_max_ratio"]
            and lsr <= pcfg["lower_shadow_max_ratio"]
        ):
            strength = min(br / pcfg["min_body_ratio"], 1.0)
            return _make_result(name, direction, strength, candle, pcfg["entry"], pcfg["stop"], validation)
    return None


def _detect_hammer_family(candle: pd.Series, cfg: dict[str, Any], trend: str) -> PatternResult | None:
    patterns = cfg["patterns"]
    lsb = shadow_to_body_ratio(candle, "lower")
    usb = shadow_to_body_ratio(candle, "upper")
    usr = upper_shadow_ratio(candle)
    lsr = lower_shadow_ratio(candle)
    validation = {
        "lower_shadow_to_body": lsb,
        "upper_shadow_ratio": usr,
        "lower_shadow_ratio": lsr,
    }

    checks = [
        ("hammer", Direction.LONG, "downtrend", is_bullish(candle) or body_ratio(candle) < 0.3),
        ("hanging_man", Direction.SHORT, "uptrend", True),
        ("shooting_star", Direction.SHORT, "uptrend", is_bearish(candle) or body_ratio(candle) < 0.3),
    ]
    for name, direction, required_trend, shape_ok in checks:
        pcfg = patterns[name]
        if trend != required_trend or not shape_ok:
            continue
        if name in ("hammer", "hanging_man"):
            if lsb < pcfg["lower_shadow_to_body_min"] or usr > pcfg["upper_shadow_max_ratio"]:
                continue
            strength = min(lsb / pcfg["lower_shadow_to_body_min"], 1.0)
        else:
            if usb < pcfg["upper_shadow_to_body_min"] or lsr > pcfg["lower_shadow_max_ratio"]:
                continue
            strength = min(usb / pcfg["upper_shadow_to_body_min"], 1.0)
            validation["upper_shadow_to_body"] = usb
        return _make_result(name, direction, strength, candle, pcfg["entry"], pcfg["stop"], validation)
    return None


def _detect_neutral_shapes(candle: pd.Series, cfg: dict[str, Any]) -> PatternResult | None:
    patterns = cfg["patterns"]
    br = body_ratio(candle)
    usr = upper_shadow_ratio(candle)
    lsr = lower_shadow_ratio(candle)
    validation = {"body_ratio": br, "upper_shadow_ratio": usr, "lower_shadow_ratio": lsr}

    doji_cfg = patterns["doji"]
    if br <= doji_cfg["body_max_ratio"]:
        strength = 1.0 - br / doji_cfg["body_max_ratio"]
        return _make_result("doji", Direction.NEUTRAL, strength, candle, "close", "low", validation)

    spin_cfg = patterns["spinning_top"]
    if br <= spin_cfg["body_max_ratio"]:
        balance = abs(usr - lsr)
        if balance <= spin_cfg["shadow_balance_tolerance"]:
            strength = 1.0 - balance / spin_cfg["shadow_balance_tolerance"]
            return _make_result(
                "spinning_top", Direction.NEUTRAL, strength, candle, "close", "low", validation
            )
    return None


def detect_single_patterns(df: pd.DataFrame, cfg: dict[str, Any]) -> PatternResult | None:
    """Detect the strongest single-candle pattern on the latest bar."""
    if df.empty:
        return None

    candle = df.iloc[-1]
    if not _global_range_ok(candle, cfg):
        return None

    trend = detect_prior_trend(df)
    candidates: list[PatternResult] = []
    for detector in (_detect_marubozu, _detect_hammer_family, _detect_neutral_shapes):
        if detector is _detect_neutral_shapes:
            result = detector(candle, cfg)
        else:
            result = detector(candle, cfg, trend)
        if result is not None:
            candidates.append(result)

    if not candidates:
        return None
    return max(candidates, key=lambda r: r.strength)
````

## File: patterns/support_resistance.py
````python
"""Support and resistance zone detection."""

from __future__ import annotations

import pandas as pd


def _swing_points(series: pd.Series, kind: str) -> list[tuple[int, float]]:
    points: list[tuple[int, float]] = []
    values = series.tolist()
    for i in range(1, len(values) - 1):
        if kind == "high" and values[i] >= values[i - 1] and values[i] >= values[i + 1]:
            points.append((i, float(values[i])))
        if kind == "low" and values[i] <= values[i - 1] and values[i] <= values[i + 1]:
            points.append((i, float(values[i])))
    return points


def _cluster_levels(levels: list[float], tolerance_pct: float = 1.5) -> list[tuple[float, float]]:
    if not levels:
        return []

    levels = sorted(levels)
    clusters: list[list[float]] = [[levels[0]]]
    for level in levels[1:]:
        anchor = clusters[-1][0]
        if anchor == 0 or abs(level - anchor) / anchor * 100.0 <= tolerance_pct:
            clusters[-1].append(level)
        else:
            clusters.append([level])

    zones: list[tuple[float, float]] = []
    for cluster in clusters:
        low = min(cluster) * 0.995
        high = max(cluster) * 1.005
        zones.append((low, high))
    return zones


def find_support_resistance_zones(df: pd.DataFrame, lookback: int) -> dict:
    """Return S/R zones and nearest levels relative to the latest close."""
    empty = {
        "support_zones": [],
        "resistance_zones": [],
        "nearest_support": None,
        "nearest_resistance": None,
    }
    if df.empty:
        return empty

    n = min(lookback, len(df))
    window = df.iloc[-n:]
    close = float(window["close"].iloc[-1])

    swing_lows = [price for _, price in _swing_points(window["low"], "low")]
    swing_highs = [price for _, price in _swing_points(window["high"], "high")]

    support_zones = _cluster_levels(swing_lows)
    resistance_zones = _cluster_levels(swing_highs)

    supports_below = [zone for zone in support_zones if zone[1] <= close]
    resistances_above = [zone for zone in resistance_zones if zone[0] >= close]

    nearest_support = max(supports_below, key=lambda z: z[1])[1] if supports_below else None
    nearest_resistance = min(resistances_above, key=lambda z: z[0])[0] if resistances_above else None

    return {
        "support_zones": support_zones,
        "resistance_zones": resistance_zones,
        "nearest_support": nearest_support,
        "nearest_resistance": nearest_resistance,
    }


def stop_aligned(stop: float, zone: tuple[float, float], max_pct: float) -> bool:
    """True when stop lies inside the zone or within `max_pct` of it."""
    low, high = zone
    if low <= stop <= high:
        return True
    if stop < low:
        distance_pct = (low - stop) / stop * 100.0 if stop else float("inf")
    else:
        distance_pct = (stop - high) / stop * 100.0 if stop else float("inf")
    return distance_pct <= max_pct
````

## File: patterns/trend.py
````python
"""Prior trend detection via swing structure and MA slope."""

from __future__ import annotations

import pandas as pd


def detect_prior_trend(df: pd.DataFrame, lookback: int = 20) -> str:
    """Classify recent price action as uptrend, downtrend, or sideways."""
    if df.empty:
        return "sideways"

    n = min(lookback, len(df))
    window = df.iloc[-n:]
    closes = window["close"]
    highs = window["high"]
    lows = window["low"]

    mid = max(n // 2, 1)
    first_high = highs.iloc[:mid].max()
    second_high = highs.iloc[mid:].max()
    first_low = lows.iloc[:mid].min()
    second_low = lows.iloc[mid:].min()

    ma_period = min(5, n)
    ma = closes.rolling(ma_period).mean().dropna()
    slope = 0.0
    if len(ma) >= 2 and ma.iloc[0] != 0:
        slope = (ma.iloc[-1] - ma.iloc[0]) / ma.iloc[0]

    highs_rising = second_high > first_high
    lows_rising = second_low > first_low
    highs_falling = second_high < first_high
    lows_falling = second_low < first_low

    if highs_rising and lows_rising and slope > 0.01:
        return "uptrend"
    if highs_falling and lows_falling and slope < -0.01:
        return "downtrend"
    return "sideways"
````

## File: patterns/volume.py
````python
"""Volume confirmation helpers."""

from __future__ import annotations

import pandas as pd


def volume_ratio(df: pd.DataFrame, period: int = 10) -> float:
    """Latest bar volume divided by the prior `period`-bar average."""
    if len(df) < 2:
        return 0.0

    use_period = min(period, len(df) - 1)
    avg = df["volume"].iloc[-(use_period + 1) : -1].mean()
    latest = float(df["volume"].iloc[-1])
    if avg <= 0:
        return 0.0
    return latest / avg


def volume_confirmed(df: pd.DataFrame, period: int, min_ratio: float) -> bool:
    return volume_ratio(df, period) >= min_ratio
````

## File: scripts/Launch Trading Analyst.command
````
#!/bin/bash
# Double-click to start the Trading Analyst app (Streamlit).
# Optional: drag this file to the Desktop or Dock for quick access.

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

pause_on_exit() {
  echo ""
  echo "Press Enter to close this window."
  read -r _
}

echo "Starting Trading Analyst…"
echo "Project: $ROOT"
echo ""

if [[ -f .env ]]; then
  set -a
  # shellcheck source=/dev/null
  source .env
  set +a
fi

if [[ ! -x .venv/bin/streamlit ]]; then
  echo "Dependencies are not installed yet. Running one-time setup (uv sync)…"
  if ! command -v uv >/dev/null 2>&1; then
    echo ""
    echo "Could not find 'uv'. Install it from https://docs.astral.sh/uv/getting-started/installation/"
    echo "Or ask whoever set up this Mac to run: uv sync --all-groups"
    pause_on_exit
    exit 1
  fi
  if ! uv sync --all-groups; then
    echo ""
    echo "Setup failed. Ask for help before trying again."
    pause_on_exit
    exit 1
  fi
fi

echo "Your browser should open automatically."
echo "To stop the app: close this window or run \"Stop Trading Analyst.command\"."
echo ""

if ! .venv/bin/streamlit run app.py; then
  echo ""
  echo "The app stopped with an error."
  pause_on_exit
  exit 1
fi

pause_on_exit
````

## File: scripts/Stop Trading Analyst.command
````
#!/bin/bash
# Double-click to stop the Streamlit app if it is still running.

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT" || exit 1

stopped=0

if pkill -f "streamlit run app.py" 2>/dev/null; then
  stopped=1
fi

# Fallback: anything listening on Streamlit's default port
if command -v lsof >/dev/null 2>&1; then
  pids=$(lsof -ti tcp:8501 2>/dev/null || true)
  if [[ -n "$pids" ]]; then
    kill $pids 2>/dev/null && stopped=1
  fi
fi

echo ""
if [[ "$stopped" -eq 1 ]]; then
  echo "Trading Analyst stopped."
else
  echo "Trading Analyst was not running (or already closed)."
fi
echo ""
echo "Press Enter to close this window."
read -r _
````

## File: strategy/diagnostics.py
````python
"""Scan diagnostics — explain why symbols did or didn't qualify."""

from __future__ import annotations

from collections import Counter
from datetime import date

import pandas as pd

from config import load_strategy, load_universe
from data.loader import load_ohlcv
from models.trade import Decision
from patterns.candle_utils import range_pct
from patterns.detect import detect_best_pattern
from patterns.single_candle import _global_range_ok, detect_single_patterns
from patterns.trend import detect_prior_trend
from strategy.scanner import analyze_stock, lookback_start


def scan_funnel(scan_date: date, symbols: list[str] | None = None) -> dict:
    """Return counts at each stage of the scanning funnel."""
    cfg = load_strategy()
    symbols = symbols or load_universe()
    lookback = cfg.get("timeframe", {}).get("lookback_months", 12)
    start = lookback_start(scan_date, lookback)

    stages: Counter[str] = Counter()
    near_misses: list[dict] = []

    for symbol in symbols:
        try:
            df = load_ohlcv(symbol, start, scan_date)
        except Exception:
            stages["data_error"] += 1
            continue

        if df is None or df.empty:
            stages["no_data"] += 1
            continue

        df = df[df.index <= pd.Timestamp(scan_date)]
        candle = df.iloc[-1]
        rp = range_pct(candle)

        if not _global_range_ok(candle, cfg):
            stages["range_too_small_or_large"] += 1
            continue

        single = detect_single_patterns(df, cfg)
        best = detect_best_pattern(df, cfg)

        if best is None:
            if single and single.direction.value == "NEUTRAL":
                stages["neutral_pattern_skipped"] += 1
                near_misses.append(
                    {
                        "symbol": symbol,
                        "reason": f"{single.pattern} detected but not a standalone trade signal",
                        "range_pct": round(rp, 2),
                    }
                )
            else:
                stages["no_candlestick_shape"] += 1
            continue

        stages["pattern_detected"] += 1
        analysis = analyze_stock(symbol, scan_date, cfg=cfg)

        if analysis.decision == Decision.TRADE:
            stages["qualified_trade"] += 1
        elif analysis.rejection:
            gate = analysis.rejection.failed_gate
            stages[f"rejected_{gate}"] += 1
            near_misses.append(
                {
                    "symbol": symbol,
                    "pattern": best.pattern,
                    "reason": analysis.rejection.message,
                    "failed_gate": gate,
                    "range_pct": round(rp, 2),
                    "prior_trend": detect_prior_trend(df),
                }
            )

    return {
        "scan_date": scan_date.isoformat(),
        "symbols_scanned": len(symbols),
        "stages": dict(stages),
        "near_misses": near_misses[:20],
    }


def format_funnel_report(funnel: dict) -> str:
    lines = [
        f"SCAN FUNNEL — {funnel['scan_date']}",
        f"Symbols scanned: {funnel['symbols_scanned']}",
        "",
        "Where stocks dropped out:",
    ]
    labels = {
        "no_data": "No OHLCV data",
        "data_error": "Data fetch error",
        "range_too_small_or_large": "Last candle range outside 1–10% (TA.md filter)",
        "no_candlestick_shape": "Last 1–3 candles don't match any pattern shape",
        "neutral_pattern_skipped": "Doji/spinning top only (not standalone signals)",
        "pattern_detected": "Pattern found → entered qualification gates",
        "qualified_trade": "Passed all mandatory gates → TRADE",
    }
    for key, count in sorted(funnel["stages"].items(), key=lambda x: -x[1]):
        if key.startswith("rejected_"):
            label = f"Rejected at gate: {key.replace('rejected_', '')}"
        else:
            label = labels.get(key, key)
        lines.append(f"  {count:3d}  {label}")

    misses = funnel.get("near_misses") or []
    if misses:
        lines.append("")
        lines.append("Near misses (pattern found but failed a gate, or neutral skipped):")
        for m in misses[:10]:
            sym = m["symbol"]
            if "failed_gate" in m:
                lines.append(f"  {sym:12s} {m.get('pattern','?')} → {m['failed_gate']}: {m['reason']}")
            else:
                lines.append(f"  {sym:12s} → {m['reason']}")

    return "\n".join(lines)
````

## File: strategy/exit_rules.py
````python
"""Shared stop / target / max-holding exit rules for backtest and paper trading."""

from __future__ import annotations

from datetime import date

import pandas as pd

from models.trade import Direction


def calc_pnl(direction: str, entry_price: float, exit_price: float, shares: int) -> float:
    if direction == Direction.LONG.value:
        return (exit_price - entry_price) * shares
    return (entry_price - exit_price) * shares


def check_bar_exit(
    direction: str,
    stop: float,
    target: float,
    max_exit_date: pd.Timestamp,
    bar: pd.Series,
    current_date: date,
) -> tuple[float | None, str]:
    high = float(bar["high"])
    low = float(bar["low"])
    close = float(bar["close"])

    if pd.Timestamp(current_date) >= max_exit_date:
        return close, "max_holding"

    if direction == Direction.LONG.value:
        if low <= stop:
            return stop, "stop"
        if high >= target:
            return target, "target"
    else:
        if high >= stop:
            return stop, "stop"
        if low <= target:
            return target, "target"

    return None, ""
````

## File: strategy/position_sizing.py
````python
"""Position sizing."""

from __future__ import annotations


def calc_position_size(
    account: float,
    risk_pct: float,
    entry: float,
    stop: float,
    multiplier: float = 1.0,
    max_position_pct: float | None = None,
) -> int:
    """Return integer share count based on fixed-fractional risk."""
    risk_per_share = abs(entry - stop)
    if risk_per_share <= 0 or account <= 0 or risk_pct <= 0:
        return 0

    risk_amount = account * (risk_pct / 100.0) * multiplier
    shares = int(risk_amount / risk_per_share)

    if max_position_pct is not None and entry > 0:
        max_shares = int((account * max_position_pct / 100.0) / entry)
        shares = min(shares, max_shares)

    return max(0, shares)
````

## File: strategy/qualification.py
````python
"""Trade qualification engine — gated checks per strategy.yaml."""

from __future__ import annotations

from datetime import date

import pandas as pd

from indicators.macd import compute_macd, macd_signal
from indicators.rsi import compute_rsi
from models.trade import (
    Decision,
    Direction,
    GateResult,
    GateType,
    RejectionReason,
    TradeAnalysis,
)
from patterns.detect import detect_best_pattern
from patterns.dow import detect_dow_patterns
from patterns.support_resistance import find_support_resistance_zones, stop_aligned
from patterns.trend import detect_prior_trend
from patterns.volume import volume_confirmed, volume_ratio
from strategy.risk import calc_rr, calc_target_from_sr


def _gate_type(cfg: dict, gate_name: str) -> GateType:
    gate_cfg = cfg.get("gates", {}).get(gate_name, {})
    raw = gate_cfg.get("type", "mandatory")
    return GateType.CONFIRMATORY if raw == "confirmatory" else GateType.MANDATORY


def _first_failed_mandatory(gate_results: list[GateResult]) -> GateResult | None:
    for g in gate_results:
        if g.gate_type == GateType.MANDATORY and not g.passed:
            return g
    return None


def _prior_trend_ok(pattern_name: str, pattern_cfg: dict, trend: str, cfg: dict) -> bool:
    exceptions = set(cfg.get("global", {}).get("prior_trend", {}).get("exceptions", []))
    if pattern_name in exceptions:
        return True
    required = pattern_cfg.get("prior_trend", "any")
    if required == "any":
        return True
    return trend == required


def _rsi_confirms(direction: Direction, rsi: float | None) -> bool:
    if rsi is None:
        return False
    if direction == Direction.LONG:
        return 40 <= rsi <= 70
    if direction == Direction.SHORT:
        return 30 <= rsi <= 60
    return False


def _macd_confirms(direction: Direction, label: str) -> bool:
    if direction == Direction.LONG:
        return label == "bullish"
    if direction == Direction.SHORT:
        return label == "bearish"
    return False


def _zone_for_level(zones: list[tuple[float, float]], level: float | None) -> tuple[float, float] | None:
    if level is None:
        return None
    for zone in zones:
        if zone[0] <= level <= zone[1]:
            return zone
    return (level * 0.995, level * 1.005)


def qualify_trade(symbol: str, df: pd.DataFrame, cfg: dict, scan_date: date) -> TradeAnalysis:
    """Run all qualification gates and return TradeAnalysis."""
    gate_results: list[GateResult] = []

    if df is None or df.empty:
        gate_results.append(
            GateResult(
                gate="pattern_detected",
                gate_type=GateType.MANDATORY,
                passed=False,
                message="no data",
            )
        )
        return _reject(symbol, scan_date, gate_results, None, "no data for symbol")

    scan_ts = pd.Timestamp(scan_date)
    df = df[df.index <= scan_ts]
    if df.empty:
        gate_results.append(
            GateResult(
                gate="pattern_detected",
                gate_type=GateType.MANDATORY,
                passed=False,
                message="no bars on or before scan date",
            )
        )
        return _reject(symbol, scan_date, gate_results, None, "no bars on scan date")

    pattern = detect_best_pattern(df, cfg)
    gate_results.append(
        GateResult(
            gate="pattern_detected",
            gate_type=_gate_type(cfg, "pattern_detected"),
            passed=pattern is not None,
            value=pattern.pattern if pattern else None,
            message="pattern detected" if pattern else "no recognizable pattern",
        )
    )
    if pattern is None:
        return _reject(symbol, scan_date, gate_results, None, "no recognizable pattern")

    prior_trend = detect_prior_trend(df)
    pattern_cfg = cfg.get("patterns", {}).get(pattern.pattern, {})
    trend_ok = _prior_trend_ok(pattern.pattern, pattern_cfg, prior_trend, cfg)
    gate_results.append(
        GateResult(
            gate="prior_trend",
            gate_type=_gate_type(cfg, "prior_trend"),
            passed=trend_ok,
            value=prior_trend,
            threshold=pattern_cfg.get("prior_trend"),
            message="prior trend valid" if trend_ok else f"prior trend {prior_trend} invalid",
        )
    )

    vol_cfg = cfg.get("volume", {})
    vol_period = vol_cfg.get("average_period", 10)
    vol_min = vol_cfg.get("minimum_ratio", 1.0)
    vol_ratio = volume_ratio(df, vol_period)
    vol_ok = volume_confirmed(df, vol_period, vol_min)
    if vol_cfg.get("confirm_both_pattern_days") and len(df) >= 2:
        prev_avg = df["volume"].iloc[-(vol_period + 1) : -1].mean()
        prev_ratio = float(df["volume"].iloc[-2]) / prev_avg if prev_avg > 0 else 0.0
        vol_ok = vol_ok and prev_ratio >= vol_min
    gate_results.append(
        GateResult(
            gate="volume_confirmed",
            gate_type=_gate_type(cfg, "volume_confirmed"),
            passed=vol_ok,
            value=round(vol_ratio, 3),
            threshold=vol_min,
            message="volume confirmed" if vol_ok else f"volume insufficient ({vol_ratio:.2f}x)",
        )
    )

    sr_bars = cfg.get("timeframe", {}).get("sr_lookback_months", 24) * 21
    sr = find_support_resistance_zones(df, sr_bars)
    support = sr["nearest_support"]
    resistance = sr["nearest_resistance"]
    sr_exists = support is not None or resistance is not None
    gate_results.append(
        GateResult(
            gate="support_resistance_exists",
            gate_type=_gate_type(cfg, "support_resistance_exists"),
            passed=sr_exists,
            value={"support": support, "resistance": resistance},
            message="S/R levels found" if sr_exists else "no S/R levels",
        )
    )

    stop = pattern.stop_reference
    max_sr_dist = cfg.get("support_resistance", {}).get("max_stop_distance_pct", 4.0)
    if pattern.direction == Direction.LONG:
        zone = _zone_for_level(sr["support_zones"], support)
    elif pattern.direction == Direction.SHORT:
        zone = _zone_for_level(sr["resistance_zones"], resistance)
    else:
        zone = None
    aligned = zone is not None and stop_aligned(stop, zone, max_sr_dist)
    sr_distance = None
    if zone is not None:
        low, high = zone
        if stop < low:
            sr_distance = (low - stop) / stop * 100.0 if stop else None
        elif stop > high:
            sr_distance = (stop - high) / stop * 100.0 if stop else None
        else:
            sr_distance = 0.0
    gate_results.append(
        GateResult(
            gate="stop_aligned_with_sr",
            gate_type=_gate_type(cfg, "stop_aligned_with_sr"),
            passed=aligned,
            value=sr_distance,
            threshold=max_sr_dist,
            message="stop aligned with S/R" if aligned else "stop not aligned with S/R",
        )
    )

    dow_evidence = detect_dow_patterns(df)
    dow_ok = len(dow_evidence) > 0
    gate_results.append(
        GateResult(
            gate="dow_pattern",
            gate_type=_gate_type(cfg, "dow_pattern"),
            passed=dow_ok,
            value=dow_evidence,
            message=f"dow evidence: {', '.join(dow_evidence)}" if dow_evidence else "no dow evidence",
        )
    )

    entry = pattern.entry_reference
    min_rr = cfg.get("risk_reward", {}).get("minimum", 1.5)
    target = calc_target_from_sr(entry, stop, pattern.direction, support, resistance, min_rr)
    rr = calc_rr(entry, stop, target, pattern.direction) if target is not None else 0.0
    rr_ok = target is not None and rr >= min_rr
    gate_results.append(
        GateResult(
            gate="risk_reward_minimum",
            gate_type=_gate_type(cfg, "risk_reward_minimum"),
            passed=rr_ok,
            value=round(rr, 3) if target else None,
            threshold=min_rr,
            message=f"R:R {rr:.2f}" if rr_ok else f"R:R {rr:.2f} below {min_rr}",
        )
    )

    ind_cfg = cfg.get("indicators", {})
    rsi_series = compute_rsi(df["close"], ind_cfg.get("rsi", {}).get("period", 14))
    rsi_val = float(rsi_series.iloc[-1]) if not rsi_series.empty and pd.notna(rsi_series.iloc[-1]) else None

    macd_df = compute_macd(
        df["close"],
        fast=ind_cfg.get("macd", {}).get("fast", 12),
        slow=ind_cfg.get("macd", {}).get("slow", 26),
        signal=ind_cfg.get("macd", {}).get("signal", 9),
    )
    macd_label = macd_signal(macd_df)
    rsi_ok = _rsi_confirms(pattern.direction, rsi_val)
    macd_ok = _macd_confirms(pattern.direction, macd_label)

    gate_results.append(
        GateResult(
            gate="macd_confirms",
            gate_type=_gate_type(cfg, "macd_confirms"),
            passed=macd_ok,
            value=macd_label,
            message="MACD confirms" if macd_ok else "MACD does not confirm",
        )
    )
    gate_results.append(
        GateResult(
            gate="rsi_confirms",
            gate_type=_gate_type(cfg, "rsi_confirms"),
            passed=rsi_ok,
            value=rsi_val,
            message="RSI confirms" if rsi_ok else "RSI does not confirm",
        )
    )

    failed = _first_failed_mandatory(gate_results)
    if failed:
        return _reject(symbol, scan_date, gate_results, pattern, failed.message, failed.gate)

    return TradeAnalysis(
        symbol=symbol,
        scan_date=scan_date,
        decision=Decision.TRADE,
        pattern=pattern,
        gate_results=gate_results,
        trade_plan=None,
        rejection=None,
    )


def _reject(
    symbol: str,
    scan_date: date,
    gate_results: list[GateResult],
    pattern,
    message: str,
    failed_gate: str = "pattern_detected",
) -> TradeAnalysis:
    return TradeAnalysis(
        symbol=symbol,
        scan_date=scan_date,
        decision=Decision.NO_TRADE,
        pattern=pattern,
        gate_results=gate_results,
        rejection=RejectionReason(
            symbol=symbol,
            pattern=pattern.pattern if pattern else None,
            failed_gate=failed_gate,
            message=message,
            gate_results=gate_results,
        ),
    )
````

## File: strategy/risk.py
````python
"""Risk/reward calculations."""

from __future__ import annotations

from models.trade import Direction


def calc_rr(entry: float, stop: float, target: float, direction: Direction) -> float:
    """Return reward/risk ratio. Returns 0.0 when risk is non-positive."""
    if direction == Direction.LONG:
        risk = entry - stop
        reward = target - entry
    elif direction == Direction.SHORT:
        risk = stop - entry
        reward = entry - target
    else:
        return 0.0

    if risk <= 0:
        return 0.0
    return reward / risk


def calc_target_from_sr(
    entry: float,
    stop: float,
    direction: Direction,
    support: float | None,
    resistance: float | None,
    min_rr: float,
) -> float | None:
    """Derive target from nearest S/R level; fall back to min_rr projection."""
    if direction == Direction.LONG:
        risk = entry - stop
        if risk <= 0:
            return None
        if resistance is not None and resistance > entry:
            target = resistance
        else:
            target = entry + risk * min_rr
        if calc_rr(entry, stop, target, direction) < min_rr:
            target = entry + risk * min_rr
        return target if calc_rr(entry, stop, target, direction) >= min_rr else None

    if direction == Direction.SHORT:
        risk = stop - entry
        if risk <= 0:
            return None
        if support is not None and support < entry:
            target = support
        else:
            target = entry - risk * min_rr
        if calc_rr(entry, stop, target, direction) < min_rr:
            target = entry - risk * min_rr
        return target if calc_rr(entry, stop, target, direction) >= min_rr else None

    return None
````

## File: strategy/scanner.py
````python
"""Universe scanner with audit trail."""

from __future__ import annotations

import argparse
import json
from datetime import date, datetime
from pathlib import Path
from typing import Callable

import pandas as pd

from config import load_strategy, load_universe
from data.loader import load_ohlcv
from models.trade import Decision, ScanResult, TradeAnalysis
from strategy.qualification import qualify_trade
from strategy.trade_plan import build_trade_plan

PROJECT_ROOT = Path(__file__).parent.parent
AUDIT_DIR = PROJECT_ROOT / "data" / "cache" / "audits"


def lookback_start(scan_date: date, months: int) -> date:
    """Return start date using calendar-month lookback."""
    return (pd.Timestamp(scan_date) - pd.DateOffset(months=months)).date()


def analyze_stock(
    symbol: str,
    scan_date: date,
    cfg: dict | None = None,
    loader: Callable[[str, date, date], pd.DataFrame] | None = None,
) -> TradeAnalysis:
    """Load OHLCV and qualify a single symbol for scan_date."""
    cfg = cfg or load_strategy()
    lookback = cfg.get("timeframe", {}).get("lookback_months", 12)
    start = lookback_start(scan_date, lookback)
    load_fn = loader or load_ohlcv

    try:
        df = load_fn(symbol, start, scan_date)
    except Exception:
        df = pd.DataFrame()

    analysis = qualify_trade(symbol, df, cfg, scan_date)
    if analysis.decision == Decision.TRADE:
        plan = build_trade_plan(analysis, cfg)
        if plan is None:
            analysis.decision = Decision.NO_TRADE
        else:
            analysis.trade_plan = plan
    return analysis


def scan_universe(
    scan_date: date,
    cfg: dict | None = None,
    symbols: list[str] | None = None,
    loader: Callable[[str, date, date], pd.DataFrame] | None = None,
    write_audit: bool = True,
) -> ScanResult:
    """Scan all universe symbols and optionally write audit JSON."""
    cfg = cfg or load_strategy()
    symbols = symbols or load_universe()

    qualified: list = []
    rejected: list = []
    no_pattern: list[str] = []

    for symbol in symbols:
        analysis = analyze_stock(symbol, scan_date, cfg=cfg, loader=loader)
        if analysis.pattern is None:
            no_pattern.append(symbol)
        elif analysis.decision == Decision.TRADE and analysis.trade_plan:
            qualified.append(analysis.trade_plan)
        elif analysis.rejection:
            rejected.append(analysis.rejection)

    result = ScanResult(
        scan_date=scan_date,
        universe=cfg.get("universe", {}).get("type", "nifty50"),
        candidates=len(symbols) - len(no_pattern),
        qualified=qualified,
        rejected=rejected,
        no_pattern=no_pattern,
        strategy_version=cfg.get("version", "1.0.0"),
        data_timestamp=datetime.now(),
    )

    if write_audit:
        _write_audit(result)

    return result


def _write_audit(result: ScanResult) -> Path:
    AUDIT_DIR.mkdir(parents=True, exist_ok=True)
    path = AUDIT_DIR / f"scan_{result.scan_date.isoformat()}.json"
    payload = json.loads(result.model_dump_json())
    path.write_text(json.dumps(payload, indent=2, default=str))
    return path


def _print_report(result: ScanResult, verbose: bool = False) -> None:
    print(f"DAILY TRADE SCAN — {result.universe.upper()} — {result.scan_date:%d %b %Y}")
    print(f"Candidates: {result.candidates} | Qualified: {len(result.qualified)}")
    print()

    if verbose or (not result.qualified and not result.rejected):
        from strategy.diagnostics import format_funnel_report, scan_funnel

        print(format_funnel_report(scan_funnel(result.scan_date)))
        print()

    for plan in result.qualified:
        print(f"{plan.symbol:10s}  {plan.direction.value:5s}  [TRADE]")
        print(f"  Pattern: {plan.pattern} | Prior trend: {plan.prior_trend}")
        print(
            f"  Volume: {plan.volume_ratio:.2f}x | R:R: {plan.rr:.2f} | "
            f"Entry: {plan.entry:.2f} | Stop: {plan.stop:.2f} | Target: {plan.target:.2f} | "
            f"Size: {plan.shares} shares"
        )
        print()

    if result.rejected:
        print("REJECTED:")
        for r in result.rejected:
            print(f"  {r.symbol:10s} → {r.message}")
        print()

    if result.no_pattern and not verbose:
        print(f"NO PATTERN: {len(result.no_pattern)} symbols")
        print("  Tip: run with --verbose to see why (range filter, shape mismatch, gate rejections)")


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan universe for trade setups")
    parser.add_argument("--date", required=True, help="Scan date (YYYY-MM-DD)")
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Show funnel: where each symbol dropped out",
    )
    args = parser.parse_args()

    scan_date = date.fromisoformat(args.date)
    result = scan_universe(scan_date)
    _print_report(result, verbose=args.verbose)


if __name__ == "__main__":
    main()
````

## File: strategy/trade_plan.py
````python
"""Build TradePlan from qualified TradeAnalysis."""

from __future__ import annotations

from datetime import datetime

from models.trade import Decision, GateType, TradeAnalysis, TradePlan
from strategy.position_sizing import calc_position_size
from strategy.risk import calc_rr, calc_target_from_sr


def _gate_value(analysis: TradeAnalysis, gate: str):
    for g in analysis.gate_results:
        if g.gate == gate:
            return g
    return None


def build_trade_plan(analysis: TradeAnalysis, cfg: dict) -> TradePlan | None:
    """Convert a qualified TradeAnalysis into a TradePlan with position sizing."""
    if analysis.decision != Decision.TRADE or analysis.pattern is None:
        return None

    pattern = analysis.pattern
    entry = pattern.entry_reference
    stop = pattern.stop_reference

    sr_gate = _gate_value(analysis, "support_resistance_exists")
    support = None
    resistance = None
    if sr_gate and isinstance(sr_gate.value, dict):
        support = sr_gate.value.get("support")
        resistance = sr_gate.value.get("resistance")

    min_rr = cfg.get("risk_reward", {}).get("minimum", 1.5)
    target = calc_target_from_sr(entry, stop, pattern.direction, support, resistance, min_rr)
    if target is None:
        return None

    rr = calc_rr(entry, stop, target, pattern.direction)
    vol_gate = _gate_value(analysis, "volume_confirmed")
    volume_ratio = float(vol_gate.value) if vol_gate and vol_gate.value is not None else 0.0

    trend_gate = _gate_value(analysis, "prior_trend")
    prior_trend = str(trend_gate.value) if trend_gate and trend_gate.value else "unknown"

    macd_gate = _gate_value(analysis, "macd_confirms")
    rsi_gate = _gate_value(analysis, "rsi_confirms")
    macd_label = str(macd_gate.value) if macd_gate and macd_gate.value else None
    rsi_val = float(rsi_gate.value) if rsi_gate and rsi_gate.value is not None else None

    multiplier = 1.0
    risk_cfg = cfg.get("risk", {})
    if macd_gate and rsi_gate and macd_gate.passed and rsi_gate.passed:
        multiplier = risk_cfg.get("indicator_confirmation_size_multiplier", 1.0)

    shares = calc_position_size(
        account=risk_cfg.get("account_size", 1_000_000),
        risk_pct=risk_cfg.get("max_risk_per_trade_pct", 0.5),
        entry=entry,
        stop=stop,
        multiplier=multiplier,
        max_position_pct=risk_cfg.get("max_position_pct"),
    )

    holding = cfg.get("timeframe", {}).get("holding_period_days", [3, 10])
    if isinstance(holding, list) and len(holding) >= 2:
        holding_period = (int(holding[0]), int(holding[1]))
    else:
        holding_period = (3, 10)

    return TradePlan(
        symbol=analysis.symbol,
        direction=pattern.direction,
        pattern=pattern.pattern,
        prior_trend=prior_trend,
        entry=entry,
        stop=stop,
        target=target,
        rr=rr,
        volume_ratio=volume_ratio,
        support=support,
        resistance=resistance,
        shares=shares,
        holding_period_days=holding_period,
        macd=macd_label,
        rsi=rsi_val,
        decision=Decision.TRADE,
        strategy_version=cfg.get("version", "1.0.0"),
        data_timestamp=datetime.now(),
        scan_date=analysis.scan_date,
    )
````

## File: tests/__init__.py
````python

````

## File: tests/test_backtest.py
````python
"""Tests for backtest layer (M5) — no network required."""

from datetime import date

import pandas as pd

from backtest.engine import run_backtest
from backtest.metrics import expectancy, max_drawdown, profit_factor, sharpe, win_rate
from backtest.reports import print_summary, save_report
from config import load_strategy


def _synthetic_symbol_data(start: date, end: date) -> pd.DataFrame:
    dates = pd.bdate_range(start=start, end=end)
    rows = []
    price = 100.0
    for i, d in enumerate(dates):
        price += 0.1 if i % 5 else -0.5
        rows.append(
            {
                "open": price,
                "high": price + 1.0,
                "low": price - 1.0,
                "close": price + 0.2,
                "volume": 1_000_000 + i * 1000,
            }
        )
    return pd.DataFrame(rows, index=dates)


def test_run_backtest_empty_data():
    cfg = load_strategy()

    def empty_loader(symbol: str, start: date, end: date) -> pd.DataFrame:
        return pd.DataFrame()

    result = run_backtest(["TEST"], date(2026, 1, 1), date(2026, 3, 1), cfg, loader=empty_loader)
    assert result.trades == []
    assert result.initial_capital > 0


def test_run_backtest_with_data(tmp_path):
    cfg = load_strategy()
    data = _synthetic_symbol_data(date(2025, 1, 1), date(2026, 9, 30))

    def mock_loader(symbol: str, start: date, end: date) -> pd.DataFrame:
        return data[(data.index >= pd.Timestamp(start)) & (data.index <= pd.Timestamp(end))]

    result = run_backtest(
        ["TEST"],
        date(2026, 6, 1),
        date(2026, 9, 1),
        cfg,
        loader=mock_loader,
        initial_capital=100_000,
    )
    assert result.equity_curve is not None
    assert len(result.equity_curve) >= 1


def test_metrics_on_empty():
    assert win_rate([]) == 0.0
    assert profit_factor([]) == 0.0
    assert expectancy([]) == 0.0
    assert max_drawdown(pd.Series()) == 0.0
    assert sharpe(pd.Series()) == 0.0


def test_save_report(tmp_path):
    cfg = load_strategy()
    data = _synthetic_symbol_data(date(2025, 1, 1), date(2026, 9, 30))

    def mock_loader(symbol: str, start: date, end: date) -> pd.DataFrame:
        return data[(data.index >= pd.Timestamp(start)) & (data.index <= pd.Timestamp(end))]

    result = run_backtest(
        ["TEST"],
        date(2026, 6, 1),
        date(2026, 8, 1),
        cfg,
        loader=mock_loader,
    )
    print_summary(result)
    equity_path, trades_path = save_report(result, output_dir=tmp_path)
    assert trades_path.exists()
````

## File: tests/test_data.py
````python
"""Tests for data layer (Milestone 2)."""

from datetime import date

import pandas as pd

from data.cache import OHLCVCache
from data.normalizer import normalize_ohlcv, slice_date_range


def _sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Open": [100.0, 101.0, 102.0],
            "High": [105.0, 106.0, 107.0],
            "Low": [99.0, 100.0, 101.0],
            "Close": [104.0, 105.0, 106.0],
            "Volume": [1000, 1100, 1200],
        },
        index=pd.to_datetime(["2026-01-01", "2026-01-02", "2026-01-03"]),
    )


def test_normalize_ohlcv_lowercase_and_sort(tmp_path):
    df = normalize_ohlcv(_sample_df(), symbol="TEST")
    assert list(df.columns) == ["open", "high", "low", "close", "volume"]
    assert df.index.is_monotonic_increasing
    assert df.iloc[-1]["close"] == 106.0


def test_slice_date_range():
    df = normalize_ohlcv(_sample_df())
    sliced = slice_date_range(df, pd.Timestamp("2026-01-02"), pd.Timestamp("2026-01-03"))
    assert len(sliced) == 2


def test_cache_read_write(tmp_path):
    cache = OHLCVCache(tmp_path)
    df = normalize_ohlcv(_sample_df())
    cache.write("RELIANCE", df, source="test")
    loaded = cache.read("RELIANCE")
    assert loaded is not None
    assert len(loaded) == 3
    meta = cache.metadata("RELIANCE")
    assert meta["source"] == "test"


def test_cache_covers_range(tmp_path):
    cache = OHLCVCache(tmp_path)
    cache.write("TCS", normalize_ohlcv(_sample_df()))
    assert cache.covers_range("TCS", pd.Timestamp("2026-01-01"), pd.Timestamp("2026-01-03"))
    assert not cache.covers_range("TCS", pd.Timestamp("2025-01-01"), pd.Timestamp("2026-01-03"))
````

## File: tests/test_models.py
````python
"""Unit tests for Pydantic models (Milestone 1)."""

from datetime import date

from models.trade import (
    Decision,
    Direction,
    GateResult,
    GateType,
    PatternResult,
    TradePlan,
)


def test_pattern_result_schema():
    p = PatternResult(
        pattern="bullish_hammer",
        direction=Direction.LONG,
        strength=0.82,
        candle_index=-1,
        entry_reference=1455.0,
        stop_reference=1418.0,
        validation={"body_ratio": 0.18},
    )
    assert p.direction == Direction.LONG
    assert p.strength == 0.82


def test_trade_plan_schema():
    plan = TradePlan(
        symbol="RELIANCE",
        direction=Direction.LONG,
        pattern="bullish_hammer",
        prior_trend="downtrend",
        entry=1455.0,
        stop=1418.0,
        target=1520.0,
        rr=1.76,
        volume_ratio=1.42,
        shares=135,
        scan_date=date(2026, 9, 19),
    )
    assert plan.decision == Decision.TRADE
    assert plan.rr >= 1.5


def test_gate_result_mandatory():
    g = GateResult(
        gate="volume_confirmed",
        gate_type=GateType.MANDATORY,
        passed=False,
        value=0.74,
        threshold=1.0,
        message="volume insufficient",
    )
    assert not g.passed
````

## File: tests/test_paper.py
````python
"""Paper trading journal integration."""

from datetime import date

import pandas as pd
import pytest

from models.trade import Direction, TradePlan
from paper.positions import open_paper_from_plan, refresh_paper_entries
from strategy.exit_rules import calc_pnl


def _sample_plan() -> TradePlan:
    return TradePlan(
        symbol="RELIANCE",
        direction=Direction.LONG,
        pattern="bullish_hammer",
        prior_trend="downtrend",
        entry=100.0,
        stop=95.0,
        target=110.0,
        rr=2.0,
        volume_ratio=1.5,
        shares=10,
        scan_date=date(2024, 1, 2),
        holding_period_days=(3, 5),
    )


@pytest.fixture(autouse=True)
def isolated_journal(tmp_path, monkeypatch):
    path = tmp_path / "trades.json"
    monkeypatch.setattr("ui.journal.JOURNAL_PATH", path)


def test_open_paper_blocks_duplicate_symbol():
    plan = _sample_plan()
    entries, err = open_paper_from_plan([], plan)
    assert err is None
    assert len(entries) == 1
    assert entries[0]["status"] == "open"

    entries2, err2 = open_paper_from_plan(entries, plan)
    assert err2 is not None
    assert "already" in err2.lower()
    assert len(entries2) == len(entries)


def test_refresh_closes_on_stop_hit():
    plan = _sample_plan()
    entries, _ = open_paper_from_plan([], plan)

    index = pd.DatetimeIndex(
        [
            pd.Timestamp("2024-01-02"),
            pd.Timestamp("2024-01-03"),
        ]
    )
    df = pd.DataFrame(
        {
            "open": [100.0, 99.0],
            "high": [101.0, 100.0],
            "low": [94.0, 98.0],
            "close": [100.0, 99.0],
        },
        index=index,
    )

    class StubLoader:
        def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame:
            return df

    refreshed = refresh_paper_entries(entries, as_of=date(2024, 1, 3), loader=StubLoader())
    closed = refreshed[0]
    assert closed["status"] == "closed"
    assert closed["exit_reason"] == "stop"
    assert closed["exit_price"] == 95.0
    assert closed["pnl"] == calc_pnl("LONG", 100.0, 95.0, 10)
````

## File: tests/test_patterns.py
````python
"""Tests for Milestone 3 pattern and indicator modules."""

import pandas as pd

from config import load_strategy
from indicators.macd import compute_macd, macd_signal
from indicators.moving_average import add_ema, add_sma
from indicators.rsi import compute_rsi
from models.trade import Direction
from patterns.candle_utils import body_ratio, is_bullish, lower_shadow_ratio, range_pct
from patterns.detect import detect_best_pattern
from patterns.dow import detect_dow_patterns
from patterns.multi_candle import detect_multi_patterns
from patterns.single_candle import detect_single_patterns
from patterns.support_resistance import find_support_resistance_zones, stop_aligned
from patterns.trend import detect_prior_trend
from patterns.volume import volume_confirmed, volume_ratio


def _df(rows: list[dict]) -> pd.DataFrame:
    return pd.DataFrame(rows)


def test_candle_utils_bullish_marubozu_shape():
    candle = {"open": 100.0, "high": 110.0, "low": 100.0, "close": 110.0}
    assert is_bullish(candle)
    assert body_ratio(candle) == 1.0
    assert lower_shadow_ratio(candle) == 0.0
    assert abs(range_pct(candle) - 9.0909) < 0.01


def test_detect_bullish_marubozu():
    cfg = load_strategy()
    df = _df(
        [
            {"open": 105, "high": 106, "low": 100, "close": 101, "volume": 1000},
            {"open": 101, "high": 111, "low": 101, "close": 111, "volume": 1200},
        ]
    )
    result = detect_single_patterns(df, cfg)
    assert result is not None
    assert result.pattern == "bullish_marubozu"
    assert result.direction == Direction.LONG


def test_detect_hammer_in_downtrend():
    cfg = load_strategy()
    base = [{"open": 120 - i, "high": 121 - i, "low": 115 - i, "close": 116 - i, "volume": 1000} for i in range(18)]
    hammer = {"open": 102.0, "high": 103.0, "low": 95.0, "close": 102.5, "volume": 1500}
    df = _df(base + [hammer])
    assert detect_prior_trend(df) == "downtrend"
    result = detect_single_patterns(df, cfg)
    assert result is not None
    assert result.pattern == "hammer"
    assert result.direction == Direction.LONG


def test_detect_bullish_engulfing():
    cfg = load_strategy()
    base = [{"open": 120 - i, "high": 121 - i, "low": 115 - i, "close": 116 - i, "volume": 1000} for i in range(18)]
    p1 = {"open": 102.0, "high": 103.0, "low": 98.0, "close": 99.0, "volume": 1000}
    p2 = {"open": 98.5, "high": 104.0, "low": 98.0, "close": 103.5, "volume": 2000}
    df = _df(base + [p1, p2])
    result = detect_multi_patterns(df, cfg)
    assert result is not None
    assert result.pattern == "bullish_engulfing"
    assert result.direction == Direction.LONG


def test_detect_best_pattern_skips_doji():
    cfg = load_strategy()
    df = _df([{"open": 100.0, "high": 101.0, "low": 99.0, "close": 100.05, "volume": 1000}])
    result = detect_best_pattern(df, cfg)
    assert result is None


def test_volume_ratio_and_confirmation():
    rows = [{"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1000} for _ in range(9)]
    rows.append({"open": 100, "high": 101, "low": 99, "close": 100, "volume": 1500})
    df = _df(rows)
    assert volume_ratio(df, period=10) == 1.5
    assert volume_confirmed(df, period=10, min_ratio=1.0)


def test_support_resistance_and_stop_alignment():
    rows = []
    for i in range(30):
        low = 95 + (i % 5)
        high = low + 5
        rows.append({"open": low + 2, "high": high, "low": low, "close": low + 3, "volume": 1000})
    df = _df(rows)
    zones = find_support_resistance_zones(df, lookback=30)
    assert zones["support_zones"]
    assert zones["resistance_zones"]
    assert stop_aligned(96.0, zones["support_zones"][0], max_pct=4.0)


def test_dow_patterns_returns_evidence():
    rows = []
    price = 100.0
    for i in range(40):
        if i < 10:
            price += 1.0
        elif i < 20:
            price += 0.1
        elif i < 30:
            price += 1.0
        else:
            price += 0.1
        rows.append({"open": price, "high": price + 1, "low": price - 1, "close": price, "volume": 1000})
    df = _df(rows)
    evidence = detect_dow_patterns(df)
    assert isinstance(evidence, list)


def test_indicators_sma_ema_rsi_macd():
    closes = pd.Series([float(100 + i + (i % 3)) for i in range(60)])
    df = _df([{"open": c, "high": c + 1, "low": c - 1, "close": c, "volume": 1000} for c in closes])

    sma_df = add_sma(df, 20)
    ema_df = add_ema(df, 20)
    assert "sma_20" in sma_df.columns
    assert "ema_20" in ema_df.columns
    assert not pd.isna(sma_df["sma_20"].iloc[-1])
    assert not pd.isna(ema_df["ema_20"].iloc[-1])

    rsi = compute_rsi(closes, period=14)
    assert 0 <= rsi.iloc[-1] <= 100

    macd_df = compute_macd(closes)
    assert {"macd", "signal", "histogram"}.issubset(macd_df.columns)
    assert macd_signal(macd_df) in {"bullish", "bearish", "neutral"}
````

## File: tests/test_strategy_config.py
````python
"""Tests for strategy.yaml contract."""

from config import load_strategy, load_universe


def test_strategy_yaml_loads():
    cfg = load_strategy()
    assert cfg["risk_reward"]["minimum"] == 1.5
    assert cfg["support_resistance"]["max_stop_distance_pct"] == 4.0
    assert cfg["volume"]["minimum_ratio"] == 1.0


def test_nifty50_universe_count():
    symbols = load_universe()
    assert len(symbols) == 50
    assert "RELIANCE" in symbols
    assert "TCS" in symbols
````

## File: tests/test_strategy.py
````python
"""Tests for strategy layer (M4) — no network required."""

from datetime import date, timedelta

import pandas as pd

from config import load_strategy
from models.trade import Decision, Direction
from strategy.position_sizing import calc_position_size
from strategy.qualification import qualify_trade
from strategy.risk import calc_rr, calc_target_from_sr
from strategy.scanner import analyze_stock, scan_universe
from strategy.trade_plan import build_trade_plan


def _make_downtrend_df(n: int = 60, base: float = 100.0) -> pd.DataFrame:
    dates = pd.bdate_range(end=date(2026, 9, 19), periods=n)
    closes = [base - i * 0.5 for i in range(n)]
    rows = []
    for i, c in enumerate(closes):
        o = c + 0.2
        h = c + 0.5
        l = c - 0.5
        vol = 1_000_000 if i < n - 1 else 2_500_000
        rows.append({"open": o, "high": h, "low": l, "close": c, "volume": vol})
    df = pd.DataFrame(rows, index=dates)
    # Hammer on last bar
    last = df.iloc[-1]
    df.iloc[-1, df.columns.get_loc("open")] = last["close"] - 0.1
    df.iloc[-1, df.columns.get_loc("close")] = last["close"]
    df.iloc[-1, df.columns.get_loc("low")] = last["close"] - 3.0
    df.iloc[-1, df.columns.get_loc("high")] = last["close"] + 0.2
    df.iloc[-1, df.columns.get_loc("volume")] = 3_000_000
    return df


def test_calc_rr_long():
    rr = calc_rr(100.0, 95.0, 110.0, Direction.LONG)
    assert rr == 2.0


def test_calc_rr_short():
    rr = calc_rr(100.0, 105.0, 90.0, Direction.SHORT)
    assert rr == 2.0


def test_calc_target_from_sr_long():
    target = calc_target_from_sr(100.0, 95.0, Direction.LONG, 90.0, 110.0, 1.5)
    assert target == 110.0
    assert calc_rr(100.0, 95.0, target, Direction.LONG) >= 1.5


def test_calc_position_size():
    shares = calc_position_size(1_000_000, 0.5, 100.0, 95.0)
    assert shares == 1000


def test_qualify_trade_no_data():
    cfg = load_strategy()
    analysis = qualify_trade("TEST", pd.DataFrame(), cfg, date(2026, 9, 19))
    assert analysis.decision == Decision.NO_TRADE


def test_qualify_and_build_plan_with_synthetic_data():
    cfg = load_strategy()
    df = _make_downtrend_df()
    analysis = qualify_trade("TEST", df, cfg, date(2026, 9, 19))
    if analysis.decision == Decision.TRADE:
        plan = build_trade_plan(analysis, cfg)
        assert plan is not None
        assert plan.shares > 0
        assert plan.rr >= cfg["risk_reward"]["minimum"]


def test_scan_universe_mock_loader(tmp_path):
    cfg = load_strategy()
    df = _make_downtrend_df()

    def mock_loader(symbol: str, start: date, end: date) -> pd.DataFrame:
        return df[(df.index >= pd.Timestamp(start)) & (df.index <= pd.Timestamp(end))]

    result = scan_universe(
        date(2026, 9, 19),
        cfg=cfg,
        symbols=["TEST"],
        loader=mock_loader,
        write_audit=False,
    )
    assert result.scan_date == date(2026, 9, 19)
    assert len(result.no_pattern) + len(result.qualified) + len(result.rejected) <= 1


def test_analyze_stock_empty_loader():
    cfg = load_strategy()

    def empty_loader(symbol: str, start: date, end: date) -> pd.DataFrame:
        return pd.DataFrame()

    analysis = analyze_stock("TEST", date(2026, 9, 19), cfg=cfg, loader=empty_loader)
    assert analysis.decision == Decision.NO_TRADE
````

## File: ui/__init__.py
````python
"""Presentation helpers for the Streamlit UI."""

from ui.display import analysis_gate_rows, scan_result_rows, trade_plan_dict
from ui.journal import JOURNAL_PATH, add_journal_entry, load_journal, save_journal

__all__ = [
    "JOURNAL_PATH",
    "add_journal_entry",
    "analysis_gate_rows",
    "load_journal",
    "save_journal",
    "scan_result_rows",
    "trade_plan_dict",
]
````

## File: ui/display.py
````python
"""Format engine outputs for Streamlit display — no business logic."""

from __future__ import annotations

from models.trade import ScanResult, TradeAnalysis, TradePlan


def scan_result_rows(scan: ScanResult) -> list[dict]:
    rows: list[dict] = []
    for plan in scan.qualified:
        rows.append(
            {
                "Symbol": plan.symbol,
                "Decision": plan.decision.value,
                "Pattern": plan.pattern,
                "Direction": plan.direction.value,
                "Prior trend": plan.prior_trend,
                "Volume": plan.volume_ratio,
                "R:R": plan.rr,
                "Entry": plan.entry,
                "Stop": plan.stop,
                "Target": plan.target,
                "Detail": "",
            }
        )
    for rejection in scan.rejected:
        rows.append(
            {
                "Symbol": rejection.symbol,
                "Decision": "REJECTED",
                "Pattern": rejection.pattern or "",
                "Direction": "",
                "Prior trend": "",
                "Volume": "",
                "R:R": "",
                "Entry": "",
                "Stop": "",
                "Target": "",
                "Detail": f"{rejection.failed_gate}: {rejection.message}",
            }
        )
    for symbol in scan.no_pattern:
        rows.append(
            {
                "Symbol": symbol,
                "Decision": "NO_PATTERN",
                "Pattern": "",
                "Direction": "",
                "Prior trend": "",
                "Volume": "",
                "R:R": "",
                "Entry": "",
                "Stop": "",
                "Target": "",
                "Detail": "No recognizable pattern",
            }
        )
    return rows


def analysis_gate_rows(analysis: TradeAnalysis) -> list[dict]:
    return [
        {
            "Gate": gate.gate,
            "Type": gate.gate_type.value,
            "Passed": gate.passed,
            "Value": gate.value,
            "Threshold": gate.threshold,
            "Message": gate.message,
        }
        for gate in analysis.gate_results
    ]


def trade_plan_dict(plan: TradePlan) -> dict[str, object]:
    return {
        "Symbol": plan.symbol,
        "Direction": plan.direction.value,
        "Pattern": plan.pattern,
        "Prior trend": plan.prior_trend,
        "Entry": plan.entry,
        "Stop": plan.stop,
        "Target": plan.target,
        "R:R": plan.rr,
        "Volume ratio": plan.volume_ratio,
        "Support": plan.support,
        "Resistance": plan.resistance,
        "Shares": plan.shares,
        "Holding period (days)": f"{plan.holding_period_days[0]}–{plan.holding_period_days[1]}",
        "MACD": plan.macd,
        "RSI": plan.rsi,
    }
````

## File: ui/journal.py
````python
"""Local JSON trade journal storage for the Streamlit UI."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).parent.parent
JOURNAL_PATH = PROJECT_ROOT / "data" / "journal" / "trades.json"


def load_journal() -> list[dict[str, Any]]:
    if not JOURNAL_PATH.exists():
        return []
    with JOURNAL_PATH.open() as handle:
        return json.load(handle)


def save_journal(entries: list[dict[str, Any]]) -> None:
    JOURNAL_PATH.parent.mkdir(parents=True, exist_ok=True)
    with JOURNAL_PATH.open("w") as handle:
        json.dump(entries, handle, indent=2, default=str)


def add_journal_entry(entries: list[dict[str, Any]], entry: dict[str, Any]) -> list[dict[str, Any]]:
    payload = dict(entry)
    payload.setdefault("created_at", datetime.now().isoformat(timespec="seconds"))
    updated = [payload, *entries]
    save_journal(updated)
    return updated
````

## File: ui/paper_actions.py
````python
"""Streamlit helpers for opening paper trades from a trade plan."""

import streamlit as st

from models.trade import TradePlan
from paper.positions import open_paper_from_plan
from ui.journal import load_journal


def paper_trade_button(plan: TradePlan, *, key: str, label: str = "Paper trade") -> None:
    if st.button(label, key=key, type="secondary", icon=":material/account_balance:"):
        entries = load_journal()
        updated, error = open_paper_from_plan(entries, plan)
        if error:
            st.error(error)
        else:
            st.session_state["journal_entries"] = updated
            st.success(f"Paper position opened for {plan.symbol}. See Journal.")
            st.rerun()
````

## File: conftest.py
````python
"""Pytest configuration — ensure project root is on sys.path."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
````

## File: backtest/__init__.py
````python
"""Backtesting engine."""

from backtest.engine import run_backtest
from backtest.metrics import expectancy, max_drawdown, profit_factor, sharpe, win_rate
from backtest.reports import print_summary, save_report

__all__ = [
    "run_backtest",
    "win_rate",
    "profit_factor",
    "max_drawdown",
    "expectancy",
    "sharpe",
    "print_summary",
    "save_report",
]
````

## File: backtest/engine.py
````python
"""Walk-forward backtest engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Callable

import pandas as pd

from models.trade import Decision
from strategy.exit_rules import calc_pnl, check_bar_exit
from strategy.scanner import analyze_stock, lookback_start


@dataclass
class BacktestTrade:
    symbol: str
    direction: str
    pattern: str
    entry_date: date
    exit_date: date
    entry_price: float
    exit_price: float
    stop: float
    target: float
    shares: int
    pnl: float
    pnl_pct: float
    exit_reason: str
    holding_days: int


@dataclass
class BacktestResult:
    trades: list[BacktestTrade] = field(default_factory=list)
    equity_curve: pd.Series = field(default_factory=pd.Series)
    initial_capital: float = 0.0


def run_backtest(
    symbols: list[str],
    start: date,
    end: date,
    cfg: dict,
    loader: Callable[[str, date, date], pd.DataFrame] | None = None,
    initial_capital: float | None = None,
) -> BacktestResult:
    """Walk-forward daily scan; enter next-day open; exit at stop/target/max holding."""
    capital = initial_capital or cfg.get("risk", {}).get("account_size", 1_000_000)
    load_fn = loader or (lambda s, a, b: pd.DataFrame())

    lookback = cfg.get("timeframe", {}).get("lookback_months", 12)
    holding_cfg = cfg.get("timeframe", {}).get("holding_period_days", [3, 10])
    max_holding = int(holding_cfg[1]) if isinstance(holding_cfg, list) else 10

    # Preload symbol data for simulation
    data_start = lookback_start(start, lookback + 1)
    symbol_data: dict[str, pd.DataFrame] = {}
    for symbol in symbols:
        try:
            df = load_fn(symbol, data_start, end)
            if df is not None and not df.empty:
                symbol_data[symbol] = df.sort_index()
        except Exception:
            continue

    if not symbol_data:
        return BacktestResult(initial_capital=capital)

    all_dates = sorted({d.date() for df in symbol_data.values() for d in df.index})
    trading_days = [d for d in all_dates if start <= d <= end]
    if not trading_days:
        return BacktestResult(initial_capital=capital)

    trades: list[BacktestTrade] = []
    equity = capital
    equity_points: list[tuple[date, float]] = [(trading_days[0], equity)]

    open_positions: list[dict] = []

    for i, scan_date in enumerate(trading_days):
        # Manage open positions using today's bar
        still_open: list[dict] = []
        for pos in open_positions:
            df = symbol_data.get(pos["symbol"])
            bar_ts = pd.Timestamp(scan_date)
            if df is None or bar_ts not in df.index:
                still_open.append(pos)
                continue

            bar = df.loc[bar_ts]
            exit_price, reason = check_bar_exit(
                pos["direction"],
                pos["stop"],
                pos["target"],
                pd.Timestamp(pos["max_exit_date"]),
                bar,
                scan_date,
            )
            if exit_price is None:
                still_open.append(pos)
                continue

            pnl = calc_pnl(pos["direction"], pos["entry_price"], exit_price, pos["shares"])
            equity += pnl
            trades.append(
                BacktestTrade(
                    symbol=pos["symbol"],
                    direction=pos["direction"],
                    pattern=pos["pattern"],
                    entry_date=pos["entry_date"],
                    exit_date=scan_date,
                    entry_price=pos["entry_price"],
                    exit_price=exit_price,
                    stop=pos["stop"],
                    target=pos["target"],
                    shares=pos["shares"],
                    pnl=pnl,
                    pnl_pct=pnl / (pos["entry_price"] * pos["shares"]) * 100 if pos["shares"] else 0,
                    exit_reason=reason,
                    holding_days=(scan_date - pos["entry_date"]).days,
                )
            )
        open_positions = still_open

        # Scan for new signals (skip last day — no next open)
        if i >= len(trading_days) - 1:
            equity_points.append((scan_date, equity))
            continue

        next_day = trading_days[i + 1]
        max_positions = cfg.get("risk", {}).get("max_open_positions", 5)
        slots = max_positions - len(open_positions)
        if slots <= 0:
            equity_points.append((scan_date, equity))
            continue

        for symbol in symbols:
            if slots <= 0:
                break
            if any(p["symbol"] == symbol for p in open_positions):
                continue

            def _loader(sym: str, s: date, e: date, _sym=symbol) -> pd.DataFrame:
                df = symbol_data.get(_sym, pd.DataFrame())
                if df.empty:
                    return df
                mask = (df.index >= pd.Timestamp(s)) & (df.index <= pd.Timestamp(e))
                return df.loc[mask]

            analysis = analyze_stock(symbol, scan_date, cfg=cfg, loader=_loader)
            if analysis.decision != Decision.TRADE or analysis.trade_plan is None:
                continue

            plan = analysis.trade_plan
            df = symbol_data.get(symbol)
            next_ts = pd.Timestamp(next_day)
            if df is None or next_ts not in df.index:
                continue

            entry_bar = df.loc[next_ts]
            entry_price = float(entry_bar["open"])
            shares = plan.shares if plan.shares > 0 else 1

            open_positions.append(
                {
                    "symbol": symbol,
                    "direction": plan.direction.value,
                    "pattern": plan.pattern,
                    "entry_date": next_day,
                    "entry_price": entry_price,
                    "stop": plan.stop,
                    "target": plan.target,
                    "shares": shares,
                    "max_exit_date": next_ts + pd.Timedelta(days=max_holding),
                }
            )
            slots -= 1

        equity_points.append((scan_date, equity))

    # Close remaining positions at last available close
    if trading_days:
        last_day = trading_days[-1]
        for pos in open_positions:
            df = symbol_data.get(pos["symbol"])
            if df is None or df.empty:
                continue
            available = df[df.index <= pd.Timestamp(last_day)]
            if available.empty:
                continue
            exit_price = float(available.iloc[-1]["close"])
            pnl = calc_pnl(pos["direction"], pos["entry_price"], exit_price, pos["shares"])
            equity += pnl
            exit_date = available.index[-1].date()
            trades.append(
                BacktestTrade(
                    symbol=pos["symbol"],
                    direction=pos["direction"],
                    pattern=pos["pattern"],
                    entry_date=pos["entry_date"],
                    exit_date=exit_date,
                    entry_price=pos["entry_price"],
                    exit_price=exit_price,
                    stop=pos["stop"],
                    target=pos["target"],
                    shares=pos["shares"],
                    pnl=pnl,
                    pnl_pct=pnl / (pos["entry_price"] * pos["shares"]) * 100 if pos["shares"] else 0,
                    exit_reason="end_of_backtest",
                    holding_days=(exit_date - pos["entry_date"]).days,
                )
            )

    equity_series = pd.Series(
        [v for _, v in equity_points],
        index=pd.DatetimeIndex([d for d, _ in equity_points]),
        name="equity",
    )

    return BacktestResult(trades=trades, equity_curve=equity_series, initial_capital=capital)
````

## File: config/strategy.yaml
````yaml
# Trading Analyst Agent — Strategy Specification
# Source: Zerodha Varsity Module 2 (Technical Analysis)
# Reference: docs/TA.md (Ch. 5-8 patterns, Ch. 18 RRR, Ch. 19 scanning)

version: "1.0.0"

data:
  provider: yfinance
  symbol_suffix: .NS
  cache_dir: data/cache

universe:
  type: nifty50
  symbols_source: config/nifty50.csv

timeframe:
  primary: 1d
  lookback_months: 12          # Ch. 19: 6-12 months for swing
  sr_lookback_months: 24       # Ch. 19: 2 years for S/R levels
  holding_period_days: [3, 10] # Ch. 1.3: short-term positional

# --- Global candle rules (Ch. 5) ---
global:
  prior_trend:
    bullish_patterns_require: downtrend
    bearish_patterns_require: uptrend
    exceptions: [bullish_marubozu, bearish_marubozu]  # Ch. 5.2: Marubozu exempt
  candle_range_pct:
    min: 1.0   # Ch. 5: avoid abnormally small candles
    max: 10.0  # Ch. 5: avoid abnormally large candles
  stoploss:
    long: lowest_low_of_pattern   # Ch. 8
    short: highest_high_of_pattern

# --- Qualification gates (Ch. 18-19) ---
gates:
  # Mandatory gates — failure = NO TRADE
  pattern_detected:
    type: mandatory
    source: "Ch. 19 Part 1"
  prior_trend:
    type: mandatory
    source: "Ch. 19 Part 2 step 2"
  volume_confirmed:
    type: mandatory
    source: "Ch. 19 Part 2 step 4"
  support_resistance_exists:
    type: mandatory
    source: "Ch. 19 Part 2 step 5"
  stop_aligned_with_sr:
    type: mandatory
    source: "Ch. 19 Part 2 step 5"
  risk_reward_minimum:
    type: mandatory
    source: "Ch. 18.5, Ch. 19 Part 2 step 7"
  # Confirmatory — can scale position size, not block trade
  dow_pattern:
    type: confirmatory
    source: "Ch. 19 Part 2 step 6"
  macd_confirms:
    type: confirmatory
    source: "Ch. 19 Part 2 step 8"
  rsi_confirms:
    type: confirmatory
    source: "Ch. 19 Part 2 step 8"

volume:
  average_period: 10
  minimum_ratio: 1.0           # Ch. 19: >= 10-day average
  confirm_both_pattern_days: true  # Ch. 18.6 checklist

support_resistance:
  max_stop_distance_pct: 4.0   # Ch. 19: skip if S/R > 4% from stop

risk_reward:
  minimum: 1.5                 # Ch. 18.5, Ch. 19

risk:
  account_size: 1000000        # INR, configurable
  max_risk_per_trade_pct: 0.5
  max_position_pct: 10.0
  max_open_positions: 5
  indicator_confirmation_size_multiplier: 1.25  # Ch. 19: increase size if MACD/RSI confirm

indicators:
  rsi:
    period: 14
  macd:
    fast: 12
    slow: 26
    signal: 9
  ma_periods: [20, 50, 100, 200]

# --- Pattern definitions (Ch. 5-8) ---
patterns:
  bullish_marubozu:
    direction: LONG
    prior_trend: any
    min_body_ratio: 0.95
    upper_shadow_max_ratio: 0.02
    lower_shadow_max_ratio: 0.02
    entry: close
    stop: low

  bearish_marubozu:
    direction: SHORT
    prior_trend: any
    min_body_ratio: 0.95
    upper_shadow_max_ratio: 0.02
    lower_shadow_max_ratio: 0.02
    entry: close
    stop: high

  hammer:
    direction: LONG
    prior_trend: downtrend
    lower_shadow_to_body_min: 2.0
    upper_shadow_max_ratio: 0.10
    open_close_tolerance_pct: 2.0
    entry: close
    stop: low

  hanging_man:
    direction: SHORT
    prior_trend: uptrend
    lower_shadow_to_body_min: 2.0
    upper_shadow_max_ratio: 0.10
    entry: close
    stop: high

  shooting_star:
    direction: SHORT
    prior_trend: uptrend
    upper_shadow_to_body_min: 2.0
    lower_shadow_max_ratio: 0.10
    entry: close
    stop: high

  doji:
    direction: NEUTRAL
    prior_trend: any
    body_max_ratio: 0.05
    standalone_trade: false
    position_size_multiplier: 0.5

  spinning_top:
    direction: NEUTRAL
    prior_trend: any
    body_max_ratio: 0.30
    shadow_balance_tolerance: 0.20
    standalone_trade: false
    position_size_multiplier: 0.5

  bullish_engulfing:
    direction: LONG
    prior_trend: downtrend
    p2_body_engulfs_p1_body: true
    entry: p2_close
    stop: min_low_p1_p2

  bearish_engulfing:
    direction: SHORT
    prior_trend: uptrend
    p2_body_engulfs_p1_body: true
    entry: p2_close
    stop: max_high_p1_p2

  bullish_harami:
    direction: LONG
    prior_trend: downtrend
    p2_inside_p1: true
    entry: p2_close
    stop: min_low_p1_p2

  bearish_harami:
    direction: SHORT
    prior_trend: uptrend
    p2_inside_p1: true
    entry: p2_close
    stop: max_high_p1_p2

  piercing_pattern:
    direction: LONG
    prior_trend: downtrend
    p2_engulf_pct_min: 50.0
    p2_engulf_pct_max: 99.99
    entry: p2_close
    stop: pattern_low

  dark_cloud_cover:
    direction: SHORT
    prior_trend: uptrend
    p2_engulf_pct_min: 50.0
    p2_engulf_pct_max: 99.99
    entry: p2_close
    stop: max_high_p1_p2

  morning_star:
    direction: LONG
    prior_trend: downtrend
    p2_gap: down
    p2_types: [doji, spinning_top]
    p3_gap: up
    p3_close_above_p1_open: true
    entry: p3_close
    stop: min_low_p1_p2_p3

  evening_star:
    direction: SHORT
    prior_trend: uptrend
    p2_gap: up
    p2_types: [doji, spinning_top]
    p3_gap: down
    entry: p3_close
    stop: max_high_p1_p2_p3
````

## File: data/__init__.py
````python
from data.cache import OHLCVCache
from data.loader import CachedDataLoader, get_loader, load_ohlcv
from data.normalizer import normalize_ohlcv

__all__ = [
    "OHLCVCache",
    "CachedDataLoader",
    "get_loader",
    "load_ohlcv",
    "normalize_ohlcv",
]
````

## File: data/loader.py
````python
"""Data loader factory with optional caching."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Protocol

import pandas as pd

from config import load_strategy
from data.adapters.yfinance_loader import YFinanceLoader
from data.cache import OHLCVCache
from data.normalizer import normalize_ohlcv, slice_date_range

PROJECT_ROOT = Path(__file__).parent.parent


class DataLoader(Protocol):
    def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame: ...


class CachedDataLoader:
    """Wraps a DataLoader with parquet caching."""

    def __init__(self, loader: DataLoader, cache: OHLCVCache, source: str = "yfinance") -> None:
        self.loader = loader
        self.cache = cache
        self.source = source

    def load_ohlcv(self, symbol: str, start: date, end: date) -> pd.DataFrame:
        start_ts = pd.Timestamp(start)
        end_ts = pd.Timestamp(end)

        if self.cache.covers_range(symbol, start_ts, end_ts):
            cached = self.cache.read_range(symbol, start_ts, end_ts)
            # Re-fetch if cache slice is stale (e.g. partial write left gaps before end date)
            if cached is not None and not cached.empty:
                last_bar = cached.index.max()
                if (end_ts.normalize() - last_bar).days <= 7:
                    return cached

        fetched = self.loader.load_ohlcv(symbol, start, end)

        if not fetched.empty:
            self.cache.merge_and_write(symbol, fetched, source=self.source)
            full = self.cache.read(symbol)
            if full is not None:
                return slice_date_range(full, start_ts, end_ts)

        return fetched

    def data_timestamp(self, symbol: str) -> str | None:
        meta = self.cache.metadata(symbol)
        return meta.get("data_timestamp") if meta else None


def _resolve_cache_dir(cfg: dict) -> Path:
    raw = cfg.get("data", {}).get("cache_dir", "data/cache")
    path = Path(raw)
    if not path.is_absolute():
        path = PROJECT_ROOT / path
    return path


def get_loader(use_cache: bool = True) -> DataLoader:
    """Build a DataLoader from strategy.yaml config."""
    cfg = load_strategy()
    data_cfg = cfg.get("data", {})
    provider = data_cfg.get("provider", "yfinance")
    symbol_suffix = data_cfg.get("symbol_suffix", ".NS")

    if provider == "yfinance":
        base: DataLoader = YFinanceLoader(symbol_suffix=symbol_suffix)
    else:
        raise ValueError(f"Unknown data provider: {provider}")

    if use_cache:
        cache = OHLCVCache(_resolve_cache_dir(cfg))
        return CachedDataLoader(base, cache, source=provider)

    return base


def load_ohlcv(symbol: str, start: date, end: date, use_cache: bool = True) -> pd.DataFrame:
    """Convenience function — load normalized OHLCV for a symbol."""
    loader = get_loader(use_cache=use_cache)
    df = loader.load_ohlcv(symbol, start, end)
    return normalize_ohlcv(df, symbol=symbol)
````

## File: data/normalizer.py
````python
"""Normalize raw OHLCV DataFrames to a consistent schema."""

from __future__ import annotations

import pandas as pd

OHLCV_COLUMNS = ["open", "high", "low", "close", "volume"]


def normalize_ohlcv(df: pd.DataFrame, symbol: str | None = None) -> pd.DataFrame:
    """Return a clean OHLCV DataFrame indexed by date (no time component).

    - Lowercase column names
    - Float dtypes for price/volume
    - Sorted ascending by date
    - Duplicate dates removed (keep last)
    - Rows with missing OHLC dropped
    - Volume NaN filled with 0
    """
    if df is None or df.empty:
        return _empty_frame()

    out = df.copy()
    out.columns = [str(c).lower() for c in out.columns]

    # yfinance may use 'adj close' — we keep raw close only
    keep = [c for c in OHLCV_COLUMNS if c in out.columns]
    if len(keep) < 5:
        raise ValueError(f"Missing required OHLCV columns for {symbol or 'unknown'}: {list(out.columns)}")

    out = out[OHLCV_COLUMNS]

    if not isinstance(out.index, pd.DatetimeIndex):
        out.index = pd.to_datetime(out.index)

    # yfinance returns Asia/Kolkata tz-aware; strip to naive dates for consistent comparisons
    if out.index.tz is not None:
        out.index = out.index.tz_localize(None)

    out.index = out.index.normalize()
    out = out[~out.index.duplicated(keep="last")]
    out = out.sort_index()

    for col in ["open", "high", "low", "close"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    out["volume"] = pd.to_numeric(out["volume"], errors="coerce").fillna(0.0)

    out = out.dropna(subset=["open", "high", "low", "close"])
    out = out.astype({"open": float, "high": float, "low": float, "close": float, "volume": float})

    # Sanity: high >= low
    invalid = out["high"] < out["low"]
    if invalid.any():
        out = out[~invalid]

    return out


def _naive_ts(ts: pd.Timestamp) -> pd.Timestamp:
    t = pd.Timestamp(ts)
    if t.tz is not None:
        t = t.tz_localize(None)
    return t.normalize()


def slice_date_range(df: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """Return rows within [start, end] inclusive."""
    if df.empty:
        return df
    start_n = _naive_ts(start)
    end_n = _naive_ts(end)
    mask = (df.index >= start_n) & (df.index <= end_n)
    return df.loc[mask]


def _empty_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=OHLCV_COLUMNS, dtype=float)
````

## File: indicators/__init__.py
````python
"""Technical indicators."""

from indicators.macd import compute_macd, macd_signal
from indicators.moving_average import add_ema, add_sma
from indicators.rsi import compute_rsi

__all__ = [
    "add_ema",
    "add_sma",
    "compute_macd",
    "compute_rsi",
    "macd_signal",
]
````

## File: llm/__init__.py
````python
from llm.analyst import explain_trade, numbers_are_valid

__all__ = ["explain_trade", "numbers_are_valid"]
````

## File: llm/analyst.py
````python
"""OpenAI analyst — explains TradePlan objects without changing numbers."""

from __future__ import annotations

import os
import re
from typing import Iterable

from llm.prompts import SYSTEM_PROMPT, build_user_message
from models.trade import TradePlan

_NUMBER_PATTERN = re.compile(r"(?<![\w.])(?:\d+\.\d+|\d+)(?:%)?")
_FLOAT_TOLERANCE = 1e-4


def _openai_base_url() -> str | None:
    """OpenAI-compatible API base URL (optional; defaults to api.openai.com)."""
    for name in ("OPENAI_BASE_URL", "OPENAI_API_BASE"):
        value = os.environ.get(name, "").strip()
        if value:
            return value
    return None


def _openai_client():
    from openai import OpenAI

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None

    kwargs: dict[str, str] = {"api_key": api_key}
    base_url = _openai_base_url()
    if base_url:
        kwargs["base_url"] = base_url
    return OpenAI(**kwargs)


def explain_trade(plan: TradePlan) -> str:
    """Return a human-readable trade explanation."""
    template = _template_explanation(plan)
    try:
        client = _openai_client()
    except ImportError:
        return template
    if client is None:
        return template

    model = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    response = client.chat.completions.create(
        model=model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(plan)},
        ],
        temperature=0.2,
    )
    text = (response.choices[0].message.content or "").strip()
    if text and numbers_are_valid(plan, text):
        return text
    return template


def numbers_are_valid(plan: TradePlan, text: str) -> bool:
    """Ensure every number in the model output matches the trade plan."""
    allowed = _plan_numbers(plan)
    for token in _extract_numbers(text):
        if not _matches_allowed(token, allowed):
            return False
    return True


def _plan_numbers(plan: TradePlan) -> set[float]:
    values: set[float] = {
        float(plan.entry),
        float(plan.stop),
        float(plan.target),
        float(plan.rr),
        float(plan.volume_ratio),
        float(plan.shares),
        float(plan.holding_period_days[0]),
        float(plan.holding_period_days[1]),
    }
    if plan.support is not None:
        values.add(float(plan.support))
    if plan.resistance is not None:
        values.add(float(plan.resistance))
    if plan.rsi is not None:
        values.add(float(plan.rsi))
    return values


def _extract_numbers(text: str) -> list[float]:
    numbers: list[float] = []
    for match in _NUMBER_PATTERN.finditer(text):
        token = match.group(0).rstrip("%")
        numbers.append(float(token))
    return numbers


def _matches_allowed(value: float, allowed: Iterable[float]) -> bool:
    return any(abs(value - candidate) <= _FLOAT_TOLERANCE for candidate in allowed)


def _template_explanation(plan: TradePlan) -> str:
    support = plan.support if plan.support is not None else "n/a"
    resistance = plan.resistance if plan.resistance is not None else "n/a"
    macd = plan.macd if plan.macd is not None else "n/a"
    rsi = plan.rsi if plan.rsi is not None else "n/a"
    hold_min, hold_max = plan.holding_period_days

    return f"""## Thesis
{plan.symbol} shows a {plan.pattern.replace("_", " ")} setup in a {plan.prior_trend} context. The engine qualified a {plan.direction.value} trade.

## Evidence
- Entry: {plan.entry}
- Stop: {plan.stop}
- Target: {plan.target}
- Risk/reward: {plan.rr}
- Volume ratio: {plan.volume_ratio}x
- Support: {support}
- Resistance: {resistance}
- MACD: {macd}
- RSI: {rsi}
- Position size: {plan.shares} shares

## Risks
The stop at {plan.stop} defines the risk boundary. A close beyond that level invalidates the pattern-based thesis.

## Invalidation
Exit or reassess if price trades through the stop ({plan.stop}) before reaching the target ({plan.target}).

## Summary
Planned {plan.direction.value} on {plan.symbol} from {plan.entry} with stop {plan.stop}, target {plan.target}, and expected holding window of {hold_min}–{hold_max} days.
"""
````

## File: pages/2_Scanner.py
````python
"""Universe scanner page."""

from datetime import date, timedelta

import streamlit as st

from strategy.scanner import scan_universe
from ui.display import scan_result_rows
from ui.paper_actions import paper_trade_button

st.header("Scanner")
st.caption("Run the full NIFTY 50 qualification scan for a selected date.")

default_date = date.today()
scan_date = st.date_input(
    "Scan date",
    value=default_date,
    max_value=default_date,
    min_value=default_date - timedelta(days=365 * 3),
)

decision_filter = st.segmented_control(
    "Show",
    options=["All", "TRADE", "REJECTED", "NO_PATTERN"],
    default="All",
)


@st.cache_data(show_spinner="Scanning universe…")
def cached_scan(selected_date: date):
    return scan_universe(selected_date)


if st.button("Run scan", type="primary", icon=":material/play_arrow:"):
    cached_scan.clear()

scan = cached_scan(scan_date)
rows = scan_result_rows(scan)

if decision_filter != "All":
    rows = [row for row in rows if row["Decision"] == decision_filter]

metric_cols = st.columns(4)
metric_cols[0].metric("Candidates", scan.candidates)
metric_cols[1].metric("Qualified", len(scan.qualified))
metric_cols[2].metric("Rejected", len(scan.rejected))
metric_cols[3].metric("No pattern", len(scan.no_pattern))

st.dataframe(rows, width="stretch", hide_index=True)

if scan.qualified:
    st.subheader("Paper trade qualified setups")
    for plan in scan.qualified:
        with st.container(border=True):
            st.markdown(f"**{plan.symbol}** — {plan.pattern.replace('_', ' ')} ({plan.direction.value})")
            st.caption(
                f"Entry {plan.entry:.2f} · Stop {plan.stop:.2f} · Target {plan.target:.2f} · "
                f"{plan.shares} shares · R:R {plan.rr:.2f}"
            )
            paper_trade_button(plan, key=f"paper_scan_{plan.symbol}_{scan_date}")

if scan.data_timestamp:
    st.caption(f"Data timestamp: {scan.data_timestamp}")
````

## File: pages/3_Stock_Analysis.py
````python
"""Single-symbol analysis page."""

from datetime import date, timedelta

import streamlit as st

from config import load_universe
from llm.analyst import explain_trade
from models.trade import Decision
from strategy.scanner import analyze_stock
from ui.display import analysis_gate_rows, trade_plan_dict
from ui.paper_actions import paper_trade_button

st.header("Stock analysis")
st.caption("Deep dive on one symbol — gates, trade plan, and optional LLM explanation.")

symbols = load_universe()
default_symbol = st.session_state.get("analysis_symbol", symbols[0] if symbols else "")

col_symbol, col_date = st.columns(2)
with col_symbol:
    symbol = st.selectbox("Symbol", symbols, index=symbols.index(default_symbol) if default_symbol in symbols else 0)
with col_date:
    scan_date = st.date_input(
        "Analysis date",
        value=date.today(),
        max_value=date.today(),
        min_value=date.today() - timedelta(days=365 * 3),
    )

st.session_state["analysis_symbol"] = symbol


@st.cache_data(show_spinner=f"Analyzing {symbol}…")
def cached_analysis(selected_symbol: str, selected_date: date):
    return analyze_stock(selected_symbol, selected_date)


if st.button("Analyze", type="primary", icon=":material/analytics:"):
    cached_analysis.clear()

analysis = cached_analysis(symbol, scan_date)

decision_label = analysis.decision.value
if analysis.decision == Decision.TRADE:
    st.success(f"{symbol} — {decision_label}")
elif analysis.rejection:
    st.warning(f"{symbol} — NO TRADE ({analysis.rejection.failed_gate})")
else:
    st.info(f"{symbol} — {decision_label}")

if analysis.pattern:
    pattern = analysis.pattern
    pattern_cols = st.columns(4)
    pattern_cols[0].metric("Pattern", pattern.pattern)
    pattern_cols[1].metric("Direction", pattern.direction.value)
    pattern_cols[2].metric("Strength", f"{pattern.strength:.2f}")
    pattern_cols[3].metric("Entry ref.", pattern.entry_reference)

st.subheader("Gate checklist")
if analysis.gate_results:
    st.dataframe(analysis_gate_rows(analysis), width="stretch", hide_index=True)
else:
    st.caption("No gate results returned.")

if analysis.trade_plan:
    st.subheader("Trade plan")
    st.table(trade_plan_dict(analysis.trade_plan))

    paper_trade_button(analysis.trade_plan, key=f"paper_{symbol}_{scan_date}")

    if st.button("Explain trade", icon=":material/psychology:"):
        with st.spinner("Generating explanation…"):
            explanation = explain_trade(analysis.trade_plan)
        st.markdown(explanation)

if analysis.rejection and analysis.rejection.message:
    st.subheader("Rejection detail")
    st.write(analysis.rejection.message)
````

## File: pages/5_Journal.py
````python
"""Paper trading journal — simulated positions from trade plans."""

from datetime import date

import streamlit as st

from paper.positions import (
    close_paper_entry,
    paper_open_entries,
    refresh_paper_entries,
    split_journal_entries,
)
from ui.journal import add_journal_entry, load_journal, save_journal

st.header("Journal")
st.caption(
    "Paper trades opened from Scanner or Stock analysis. "
    "Positions update on refresh using the same stop, target, and max-holding rules as backtest."
)

if st.button("Refresh positions", type="primary", icon=":material/sync:"):
    with st.spinner("Updating open paper trades…"):
        entries = refresh_paper_entries(load_journal())
    st.session_state["journal_entries"] = entries
    st.rerun()

entries = load_journal()
paper_entries, manual_entries = split_journal_entries(entries)
open_paper = paper_open_entries(entries)
closed_paper = [e for e in paper_entries if e.get("status") == "closed"]

total_realized = sum(float(e.get("pnl", 0)) for e in closed_paper)
unrealized = sum(float(e.get("unrealized_pnl", 0)) for e in open_paper)

metric_cols = st.columns(4)
metric_cols[0].metric("Open paper", len(open_paper))
metric_cols[1].metric("Closed paper", len(closed_paper))
metric_cols[2].metric("Realized P&L", f"₹{total_realized:,.0f}")
metric_cols[3].metric("Unrealized P&L", f"₹{unrealized:,.0f}")

st.subheader("Open paper positions")
if not open_paper:
    st.info("No open paper positions. Open one from **Scanner** or **Stock analysis** when a trade qualifies.")
else:
    st.dataframe(open_paper, width="stretch", hide_index=True)
    with st.expander("Close a position manually"):
        choice = st.selectbox(
            "Position",
            open_paper,
            format_func=lambda e: f"{e['symbol']} @ {e['entry']} ({e['trade_date']})",
        )
        exit_price = st.number_input("Exit price", min_value=0.0, format="%.2f", value=float(choice["entry"]))
        if st.button("Close at price", icon=":material/close:"):
            close_paper_entry(entries, choice["id"], exit_price=exit_price, reason="manual")
            st.success("Position closed.")
            st.rerun()

st.subheader("Closed paper trades")
if not closed_paper:
    st.caption("No closed paper trades yet.")
else:
    st.dataframe(closed_paper, width="stretch", hide_index=True)

with st.expander("Manual log (optional)", expanded=False):
    st.caption("For trades taken outside this app — not simulated.")
    with st.form("journal_entry", border=True):
        symbol = st.text_input("Symbol", placeholder="RELIANCE")
        trade_date = st.date_input("Trade date", value=date.today())
        direction = st.selectbox("Direction", ["LONG", "SHORT"])
        entry = st.number_input("Entry", min_value=0.0, format="%.2f")
        stop = st.number_input("Stop", min_value=0.0, format="%.2f")
        target = st.number_input("Target", min_value=0.0, format="%.2f")
        shares = st.number_input("Shares", min_value=1, step=1)
        outcome = st.selectbox("Outcome", ["Open", "Win", "Loss", "Breakeven"])
        notes = st.text_area("Notes", placeholder="Setup notes, execution details…")
        submitted = st.form_submit_button("Save entry", type="primary", icon=":material/save:")

    if submitted:
        if not symbol.strip():
            st.error("Symbol is required.")
        else:
            payload = {
                "type": "manual",
                "symbol": symbol.strip().upper(),
                "trade_date": trade_date.isoformat(),
                "direction": direction,
                "entry": entry,
                "stop": stop,
                "target": target,
                "shares": int(shares),
                "outcome": outcome,
                "notes": notes.strip(),
            }
            add_journal_entry(entries, payload)
            st.success("Manual entry saved.")
            st.rerun()

    if manual_entries:
        st.dataframe(manual_entries, width="stretch", hide_index=True)

if st.button("Clear entire journal", icon=":material/delete:"):
    save_journal([])
    st.warning("Journal cleared.")
    st.rerun()
````

## File: patterns/__init__.py
````python
"""Candlestick and structure pattern detectors."""

from patterns.candle_utils import (
    body_ratio,
    is_bearish,
    is_bullish,
    lower_shadow_ratio,
    range_pct,
    upper_shadow_ratio,
)
from patterns.detect import detect_best_pattern
from patterns.dow import detect_dow_patterns
from patterns.multi_candle import detect_multi_patterns
from patterns.single_candle import detect_single_patterns
from patterns.support_resistance import find_support_resistance_zones, stop_aligned
from patterns.trend import detect_prior_trend
from patterns.volume import volume_confirmed, volume_ratio

__all__ = [
    "body_ratio",
    "detect_best_pattern",
    "detect_dow_patterns",
    "detect_multi_patterns",
    "detect_prior_trend",
    "detect_single_patterns",
    "find_support_resistance_zones",
    "is_bearish",
    "is_bullish",
    "lower_shadow_ratio",
    "range_pct",
    "stop_aligned",
    "upper_shadow_ratio",
    "volume_confirmed",
    "volume_ratio",
]
````

## File: strategy/__init__.py
````python
"""Trade qualification and scanning."""

from strategy.position_sizing import calc_position_size
from strategy.qualification import qualify_trade
from strategy.risk import calc_rr, calc_target_from_sr
from strategy.trade_plan import build_trade_plan

__all__ = [
    "calc_rr",
    "calc_target_from_sr",
    "calc_position_size",
    "qualify_trade",
    "build_trade_plan",
    "analyze_stock",
    "scan_universe",
]


def __getattr__(name: str):
    if name in ("analyze_stock", "scan_universe"):
        from strategy.scanner import analyze_stock, scan_universe

        return analyze_stock if name == "analyze_stock" else scan_universe
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
````

## File: tests/tests_llm.py
````python
"""Tests for the LLM analyst layer (no live API calls)."""

from datetime import date
from unittest.mock import MagicMock, patch

import pytest

from llm.analyst import explain_trade, numbers_are_valid
from models.trade import Direction, TradePlan


@pytest.fixture
def sample_plan() -> TradePlan:
    return TradePlan(
        symbol="RELIANCE",
        direction=Direction.LONG,
        pattern="bullish_hammer",
        prior_trend="downtrend",
        entry=1455.0,
        stop=1418.0,
        target=1520.0,
        rr=1.76,
        volume_ratio=1.42,
        support=1420.0,
        resistance=1530.0,
        shares=135,
        macd="bullish",
        rsi=54.0,
        scan_date=date(2026, 9, 19),
    )


def test_template_explanation_without_api_key(sample_plan, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    explanation = explain_trade(sample_plan)
    assert "1455" in explanation
    assert "1418" in explanation
    assert "1520" in explanation
    assert "1.76" in explanation
    assert "Thesis" in explanation


def test_numbers_are_valid_accepts_plan_values(sample_plan):
    text = (
        f"Entry {sample_plan.entry}, stop {sample_plan.stop}, "
        f"target {sample_plan.target}, R:R {sample_plan.rr}, "
        f"size {sample_plan.shares} shares over 3-10 days."
    )
    assert numbers_are_valid(sample_plan, text)


def test_numbers_are_valid_rejects_altered_values(sample_plan):
    text = f"Entry {sample_plan.entry + 1}, stop {sample_plan.stop}, target {sample_plan.target}"
    assert not numbers_are_valid(sample_plan, text)


@patch("openai.OpenAI")
def test_explain_trade_uses_openai_when_key_present(mock_openai_cls, sample_plan, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.delenv("OPENAI_BASE_URL", raising=False)
    monkeypatch.delenv("OPENAI_API_BASE", raising=False)

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[
            MagicMock(
                message=MagicMock(
                    content=(
                        "## Thesis\n"
                        f"Entry {sample_plan.entry}, stop {sample_plan.stop}, "
                        f"target {sample_plan.target}, R:R {sample_plan.rr}."
                    )
                )
            )
        ]
    )

    explanation = explain_trade(sample_plan)
    assert str(sample_plan.entry) in explanation
    mock_client.chat.completions.create.assert_called_once()
    mock_openai_cls.assert_called_once_with(api_key="test-key")


@patch("openai.OpenAI")
def test_explain_trade_uses_custom_base_url(mock_openai_cls, sample_plan, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:11434/v1")

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[
            MagicMock(
                message=MagicMock(
                    content=(
                        f"Entry {sample_plan.entry}, stop {sample_plan.stop}, "
                        f"target {sample_plan.target}, R:R {sample_plan.rr}."
                    )
                )
            )
        ]
    )

    explain_trade(sample_plan)
    mock_openai_cls.assert_called_once_with(
        api_key="test-key",
        base_url="http://localhost:11434/v1",
    )


@patch("openai.OpenAI")
def test_explain_trade_falls_back_on_invalid_numbers(mock_openai_cls, sample_plan, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    mock_client = MagicMock()
    mock_openai_cls.return_value = mock_client
    mock_client.chat.completions.create.return_value = MagicMock(
        choices=[MagicMock(message=MagicMock(content="Entry 9999, stop 1418, target 1520."))]
    )

    explanation = explain_trade(sample_plan)
    assert "9999" not in explanation
    assert str(sample_plan.entry) in explanation
````

## File: .gitignore
````
# Python
__pycache__/
*.py[cod]
*.egg-info/
.venv/
venv/

# uv
.python-version
dist/
build/
.pytest_cache/
htmlcov/
.coverage
.mypy_cache/
.ruff_cache/

# Environment & secrets
.env
.env.*
*.pem
credentials.json

# Data cache
data/cache/
*.parquet
*.sqlite

# IDE
.idea/
.vscode/
*.swp

# OS
.DS_Store
Thumbs.db

# Backtest outputs
backtest/output/
*.png
!docs/**/*.png

# Streamlit
.streamlit/secrets.toml
````

## File: app.py
````python
"""Trading Analyst Agent — Streamlit entry point."""

import streamlit as st

st.set_page_config(
    page_title="Trading Analyst Agent",
    page_icon=":material/candlestick_chart:",
    layout="wide",
)

dashboard = st.Page(
    "pages/1_Dashboard.py",
    title="Dashboard",
    icon=":material/dashboard:",
    default=True,
)
scanner = st.Page("pages/2_Scanner.py", title="Scanner", icon=":material/search:")
analysis = st.Page(
    "pages/3_Stock_Analysis.py",
    title="Stock analysis",
    icon=":material/analytics:",
)
backtest = st.Page("pages/4_Backtest.py", title="Backtest", icon=":material/timeline:")
journal = st.Page("pages/5_Journal.py", title="Journal", icon=":material/book:")

pg = st.navigation([dashboard, scanner, analysis, backtest, journal])
pg.run()
````

## File: pyproject.toml
````toml
[project]
name = "trading-analyst"
version = "0.1.0"
description = "Deterministic EOD swing-trading analysis engine with LLM explanations"
readme = "README.md"
requires-python = ">=3.11"
dependencies = [
    "pandas>=2.2.0",
    "numpy>=1.26.0",
    "pydantic>=2.6.0",
    "pyyaml>=6.0.1",
    "yfinance>=0.2.36",
    "pyarrow>=15.0.0",
    "ta-lib>=0.4.28; sys_platform != 'win32'",
    "streamlit>=1.32.0",
    "plotly>=5.19.0",
    "openai>=1.14.0",
    "matplotlib>=3.8.0",
    "watchdog>=6.0.0",
]

[dependency-groups]
dev = [
    "pytest>=8.0.0",
    "pytest-cov>=4.1.0",
]

[project.scripts]
taa-scan = "strategy.scanner:main"
taa-backtest = "backtest.run:main"

[tool.uv]
package = false

[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py", "tests_*.py"]
markers = [
    "integration: tests that fetch live market data",
]
````

## File: PLAN.md
````markdown
# Trading Analyst Agent (TAA) — Story-Level Execution Plan

## North Star

Build a **deterministic trading-analysis engine** with an **LLM analyst on top**. Python computes every trade decision; the LLM only explains pre-computed evidence.

**Core question the app answers:**

> Given today's EOD market data, are there any technically valid trades in my universe, and if so, what are the exact entry, stop-loss, target, position size, and expected holding period?

**Source of truth:** [TA.md](/Users/rparthas/git/DigitalBrain/0.Inbox/TA.md) — Zerodha Varsity Module 2 (Technical Analysis), especially Chapter 19 scanning checklist and Chapter 18 RRR rules.

**Workspace:** [`/Users/rparthas/git/Trading`](/Users/rparthas/git/Trading) — all milestones M0–M7 complete.

---

## Guiding Principles

1. **Strategy validity ≠ empirical validity** — the engine can say "valid setup per methodology" without predicting price direction.
2. **NO TRADE is a first-class outcome** — most days should produce zero qualified trades (TA.md: 4–5 shortlisted → 0–2 qualify).
3. **Quantified rules only** — no `if candle looks bullish`; every pattern uses explicit ratios/tolerances.
4. **Gated qualification, not weighted scoring** — mandatory gates first, confirmatory indicators last.
5. **Backtest before live recommendations** — Milestone 5 is a hard gate.
6. **Data source is pluggable** — abstract `DataLoader` interface; pick Yahoo/NSE/Kite during implementation without rewriting strategy code.

---

## Architecture

```mermaid
flowchart TD
    subgraph dataLayer [Data Layer]
        Sources[MarketDataSources]
        Loader[DataLoaderInterface]
        Normalizer[OHLCVNormalizer]
        Sources --> Loader --> Normalizer
    end

    subgraph taEngine [Technical Analysis Engine]
        Candles[CandlestickEngine]
        Trend[TrendEngine]
        Volume[VolumeEngine]
        SR[SupportResistanceEngine]
        Dow[DowPatternEngine]
        Indicators[IndicatorEngine]
        RR[RiskRewardEngine]
    end

    subgraph decision [Decision Layer]
        Scanner[UniverseScanner]
        Qualify[TradeQualificationEngine]
        Risk[PositionSizing]
        Plan[TradePlanObject]
    end

    subgraph presentation [Presentation Layer]
        Backtest[BacktestEngine]
        Streamlit[StreamlitUI]
        LLM[OpenAIAnalyst]
        Audit[AuditTrail]
    end

    Normalizer --> taEngine
    taEngine --> Qualify
    Scanner --> Qualify
    Qualify -->|QUALIFIED| Risk --> Plan
    Qualify -->|REJECTED| Audit
    Plan --> Backtest
    Plan --> Streamlit
    Plan --> LLM
    LLM --> Streamlit
```

**Signal priority (from TA.md Chapter 19):**

```text
Pattern → Prior Trend → Volume → S/R alignment → Dow structure → R:R ≥ 1.5 → MACD/RSI (confirmatory)
```

---

## Repository Bootstrap (Day 0)

**Goal:** Create empty repo with plan and project skeleton — no strategy code yet.

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S0.1 | Initialize git repo | `git init -b main` in `/Users/rparthas/git/Trading`; `.gitignore` covers `.env`, `__pycache__`, `.venv`, `data/cache/` |
| S0.2 | Add project plan | `PLAN.md` (this document) committed as first artifact |
| S0.3 | Add README | One-page overview: purpose, architecture diagram, milestone roadmap, how to run (placeholder) |
| S0.4 | Scaffold directories | Empty package dirs per structure below; `pyproject.toml` + `uv.lock` for deps |
| S0.5 | Push to Cursor-hosted repo | Follow `new-repo` skill: `origin repo create trading-analyst`, push `main` |

### Target structure

```text
trading-analyst/
├── PLAN.md
├── README.md
├── app.py
├── config/
│   └── strategy.yaml          # Milestone 1 deliverable
├── data/
│   ├── loader.py              # Abstract DataLoader protocol
│   ├── normalizer.py
│   └── cache.py
├── patterns/
│   ├── single_candle.py
│   ├── multi_candle.py
│   ├── trend.py
│   ├── support_resistance.py
│   └── dow.py
├── indicators/
│   ├── moving_average.py
│   ├── rsi.py
│   ├── macd.py
│   └── bollinger.py
├── strategy/
│   ├── scanner.py
│   ├── qualification.py
│   ├── risk.py
│   ├── position_sizing.py
│   └── trade_plan.py
├── backtest/
│   ├── engine.py
│   ├── metrics.py
│   └── reports.py
├── llm/
│   ├── analyst.py             # OpenAI
│   └── prompts.py
├── models/
│   ├── market.py
│   └── trade.py
└── tests/
```

---

## Milestone 1 — Strategy Specification (The Contract)

**Epic:** Convert TA.md into machine-readable, testable rules.

### Key thresholds (from TA.md)

| Rule | Value | Source |
|------|-------|--------|
| Universe | NIFTY 50 | Ch. 19 |
| Timeframe | Daily EOD | Ch. 19 |
| Lookback | 6–12 months (2 years for S/R) | Ch. 19 |
| Volume confirmation | `volume >= 10-day avg` | Ch. 19 |
| S/R stop alignment | S/R within 4% of pattern stop | Ch. 19 |
| Minimum R:R | 1.5 | Ch. 18–19 |
| Prior trend | Bullish patterns need prior downtrend; bearish need prior uptrend (Marubozu exempt) | Ch. 5–8 |
| Indicators | MACD + RSI confirmatory; can scale position size | Ch. 18–19 |

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S1.1 | Author `strategy.yaml` | All thresholds above configurable; pattern tolerances documented |
| S1.2 | Define pattern rule specs | Each of 15 candlestick patterns has explicit ratio definitions (body/shadow/range) |
| S1.3 | Define gate types | Each checklist item tagged `mandatory` or `confirmatory` |
| S1.4 | Define output schemas | `PatternResult`, `TradeAnalysis`, `RejectionReason`, `TradePlan` Pydantic/dataclass models in `models/` |
| S1.5 | Document Marubozu exception | Prior-trend gate bypassed; entry/stop rules explicit |

### `strategy.yaml` skeleton

```yaml
universe:
  type: nifty50
  symbols_source: config/nifty50.csv

timeframe:
  primary: 1d
  lookback_months: 12
  sr_lookback_months: 24

volume:
  average_period: 10
  minimum_ratio: 1.0

support_resistance:
  max_stop_distance_pct: 4.0

risk_reward:
  minimum: 1.5

risk:
  max_risk_per_trade_pct: 0.5
  max_position_pct: 10
  max_open_positions: 5

indicators:
  rsi: { period: 14 }
  macd: { fast: 12, slow: 26, signal: 9 }
  ma_periods: [20, 50, 100, 200]

patterns:
  marubozu:
    shadow_tolerance_pct: 0.2   # to be calibrated against TA.md examples
    min_body_ratio: 0.95
  hammer:
    lower_shadow_min_ratio: 2.0  # shadow:body per TA.md
```

---

## Milestone 2 — Market Data Layer

**Epic:** Reliable, normalized OHLCV for NIFTY 50 daily bars.

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S2.1 | `DataLoader` protocol | `load_ohlcv(symbol, start, end) -> DataFrame` with columns `open, high, low, close, volume, date` |
| S2.2 | First adapter implementation | One working adapter (likely `yfinance` for MVP speed); swappable via config |
| S2.3 | NIFTY 50 symbol list | `config/nifty50.csv` with current constituents |
| S2.4 | Normalizer | Corporate-action-safe dtypes, sorted dates, missing-bar handling |
| S2.5 | Cache layer | Local parquet/SQLite cache to avoid re-fetching; `data_timestamp` tracked |
| S2.6 | Tests | Loader returns valid data for RELIANCE, TCS; handles weekends/holidays |

---

## Milestone 3 — Technical Analysis Engine

**Epic:** Deterministic, unit-tested analysis modules.

### Stories by module

**Candlesticks (S3.1–S3.3)**

| Pattern Group | Patterns |
|---------------|----------|
| Single | Marubozu (bull/bear), Doji, Spinning Top, Hammer, Hanging Man, Shooting Star |
| Multi | Engulfing (bull/bear), Harami (bull/bear), Piercing, Dark Cloud, Morning Star, Evening Star |

Each detector returns structured output:

```python
{
  "pattern": "bullish_hammer",
  "direction": "LONG",
  "strength": 0.82,
  "candle_index": -1,
  "entry_reference": 1455.0,
  "stop_reference": 1418.0,
  "validation": { "body_ratio": 0.18, "lower_shadow_ratio": 0.63 }
}
```

**Trend (S3.4):** `detect_prior_trend()`, `detect_primary_trend()`, `detect_secondary_trend()` via swing highs/lows + MA slope.

**Volume (S3.5):** 10-day average ratio; tier labels (1.0x acceptable, 1.25x strong, etc.) as metadata only.

**S/R (S3.6):** Zone-based output (not single magic number); swing highs/lows, reaction zones; 4% stop-distance check.

**Dow (S3.7):** Double/triple top/bottom, flags, range breakouts — evidence objects, not confidence scores.

**Indicators (S3.8):** SMA/EMA (20/50/100/200), RSI(14), MACD(12,26,9). Bollinger Bands stubbed for V2.

**Tests (S3.9):** Fixture candles per pattern; golden-file tests against known TA.md chart examples.

---

## Milestone 4 — Trade Qualification Engine

**Epic:** `analyze_stock()` and `scan_universe()` with full rejection audit trail.

### Qualification gate flow

```mermaid
flowchart TD
    Start[PatternDetected] --> TrendGate{PriorTrendValid}
    TrendGate -->|No| Reject1[REJECT: prior_trend]
    TrendGate -->|Yes| VolGate{VolumeConfirmed}
    VolGate -->|No| Reject2[REJECT: volume]
    VolGate -->|Yes| SRGate{SupportResistanceExists}
    SRGate -->|No| Reject3[REJECT: no_sr]
    SRGate -->|Yes| AlignGate{StopWithin4PctOfSR}
    AlignGate -->|No| Reject4[REJECT: sr_distance]
    AlignGate -->|Yes| DowCheck[DowPatternEvidence]
    DowCheck --> RRGate{RRGte1_5}
    RRGate -->|No| Reject5[REJECT: rr_below_threshold]
    RRGate -->|Yes| IndCheck[MACD_RSI_Confirmatory]
    IndCheck --> Trade[TRADE_QUALIFIED]
```

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S4.1 | `analyze_stock(symbol, date)` | Returns `TradeAnalysis` with per-gate pass/fail + rejection reasons |
| S4.2 | `scan_universe(date)` | Scans all NIFTY 50; returns `{qualified: [], rejected: [], no_pattern: []}` |
| S4.3 | R:R engine | Entry/stop from pattern; target from nearest S/R; `rr = reward/risk` |
| S4.4 | Position sizing | `shares = (account * risk_pct) / (entry - stop)`; indicator confirmation scales size |
| S4.5 | Trade plan object | Entry, stop, target, R:R, shares, holding period (3–10 days), direction |
| S4.6 | Audit record | Every scan writes timestamped JSON/parquet with `strategy_version`, `data_timestamp`, all gate results |
| S4.7 | CLI smoke test | `python -m strategy.scanner --date 2026-09-19` prints daily scan report |

### Example output (target UX)

```text
DAILY TRADE SCAN — NIFTY 50 — 19 Sep 2026
Candidates: 4 | Qualified: 1

RELIANCE  LONG  [TRADE]
  Pattern: Bullish Hammer | Prior trend: Downtrend
  Volume: 1.42x | S/R: aligned | R:R: 1.76
  Entry: 1455 | Stop: 1418 | Target: 1520 | Size: 135 shares

REJECTED:
  TCS       → R:R 1.18
  INFY      → volume insufficient (0.74x)
  HDFCBANK  → no recognizable pattern
```

---

## Milestone 5 — Backtesting (Validation Gate)

**Epic:** Prove (or disprove) methodology expectancy before any live recommendations.

**This milestone blocks Milestones 6–7.**

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S5.1 | Backtest engine | Walk-forward daily scan over historical period (2018–2026 target) |
| S5.2 | Trade simulation | Enter at next-day open (configurable); exit at stop, target, or max holding period |
| S5.3 | Core metrics | Win rate, avg win/loss, expectancy, profit factor, max drawdown, Sharpe, avg holding days |
| S5.4 | Strategy breakdowns | Performance by pattern, R:R bucket, volume tier, with/without MACD/RSI |
| S5.5 | Report output | `python backtest/run.py` → console summary + equity curve PNG + CSV trade log |
| S5.6 | Out-of-sample split | Train rules on 2018–2023, validate 2024–2026; no parameter optimization in V1 |

### Go/no-go criteria (suggested)

- Engine runs end-to-end without errors on full NIFTY 50 history
- Rejection reasons are auditable and sum to 100% of decisions
- Results are directionally sensible (not 90% win rate — that signals overfitting)
- Team reviews pattern-level expectancy before proceeding

---

## Milestone 6 — Streamlit UI

**Epic:** Presentation layer over the working engine — no business logic in UI.

### Screens

| Screen | Purpose |
|--------|---------|
| Dashboard | Market status, today's qualified trades, rejected summary |
| Stock Analysis | Single-symbol deep dive: chart, pattern, gates, trade plan |
| Scanner | Sortable table: Pattern, Trend, Volume, S/R, R:R, Indicators, Decision |
| Backtest | Equity curve, monthly returns, pattern performance |
| Trade Journal | Manual log of taken trades + outcomes (V1: local storage) |

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S6.1 | `app.py` multi-page Streamlit shell | 5 pages wired; shared config from `strategy.yaml` |
| S6.2 | Scanner page | Runs `scan_universe()` for selected date; color-coded TRADE/REJECT |
| S6.3 | Stock analysis page | Candlestick chart (plotly/mplfinance); gate checklist with checkmarks |
| S6.4 | Backtest page | Upload or select cached backtest results; render metrics + charts |
| S6.5 | Rejection drill-down | Click rejected row → see per-gate failure reasons |

---

## Milestone 7 — OpenAI Analyst Layer

**Epic:** Human-readable explanations that cannot alter numbers.

### Stories

| ID | Story | Acceptance Criteria |
|----|-------|---------------------|
| S7.1 | `llm/analyst.py` | Accepts `TradePlan` JSON; returns structured explanation |
| S7.2 | Prompt templates | Sections: thesis, evidence, risks, invalidation, summary |
| S7.3 | Guardrails | LLM output validated: no numeric fields differ from input; retry on violation |
| S7.4 | NO TRADE narrative | LLM explains why zero trades today using rejection aggregate |
| S7.5 | Streamlit integration | "Explain" button on qualified trades; explanation cached in audit log |

### LLM input contract (immutable fields)

```json
{
  "symbol": "RELIANCE",
  "direction": "LONG",
  "pattern": "bullish_hammer",
  "prior_trend": "downtrend",
  "volume_ratio": 1.42,
  "support": 1420,
  "entry": 1455,
  "stop": 1418,
  "target": 1520,
  "rr": 1.76,
  "macd": "bullish",
  "rsi": 54
}
```

---

## V1 Scope Boundaries

### In scope

- NIFTY 50, daily EOD, 15 candlestick patterns
- Trend, volume, S/R, Dow, R:R, position sizing
- LONG / SHORT / NO TRADE
- Backtesting (mandatory gate)
- Streamlit UI
- OpenAI explanation layer

### Explicitly out of scope (V2+)

- Intraday / scalping (different R:R rules per TA.md Ch. 19.5)
- Options, futures, order execution
- News sentiment, fundamentals, ML prediction
- Parameter optimization / curve fitting
- NIFTY 100/200 expansion (after V1 validated)

---

## Suggested Sprint Sequence

| Sprint | Milestone | Duration (est.) | Deliverable |
|--------|-----------|-----------------|-------------|
| 0 | Repo bootstrap | 1 day | Empty repo + PLAN.md + skeleton |
| 1 | M1 Strategy spec | 3–5 days | `strategy.yaml` + models + pattern specs |
| 2 | M2 Data layer | 3–5 days | `load_ohlcv()` + cache + tests |
| 3–4 | M3 TA engine | 2–3 weeks | All pattern/trend/S/R/volume/indicator modules + tests |
| 5 | M4 Qualification | 1–2 weeks | `scan_universe()` + audit trail + CLI |
| 6 | M5 Backtest | 1–2 weeks | Historical validation + reports |
| 7 | M6 Streamlit | 1 week | 5-screen UI |
| 8 | M7 LLM analyst | 3–5 days | OpenAI explanations |

**Total estimate:** 8–10 weeks for a single developer, assuming part-time effort stretches longer.

---

## Risk Register

| Risk | Mitigation |
|------|------------|
| Pattern rules too vague | Every rule has numeric tolerance + unit test fixture |
| Data quality (splits, holidays) | Normalizer + manual spot-check against known charts |
| Overfitting during backtest | V1 uses fixed rules; out-of-sample split; no parameter sweeps |
| LLM hallucinating prices | Schema validation; numbers only from engine |
| NSE data access fragility | `DataLoader` abstraction; cache aggressively |

---

## Definition of Done (Project)

1. Evening workflow works: fetch EOD → scan NIFTY 50 → output 0–N trade plans with rejection audit
2. Backtest runs on 2018–2026 with full metrics report
3. Streamlit shows dashboard, scanner, stock analysis, backtest, journal
4. OpenAI explains qualified trades without altering numbers
5. "NO TRADE TODAY" renders cleanly with aggregate rejection reasons
6. All gates traceable to TA.md chapter references in `strategy.yaml` comments
````

## File: README.md
````markdown
# Trading Analyst Agent (TAA)

A deterministic EOD swing-trading analysis engine with an LLM analyst on top.

Python computes every trade decision — entry, stop, target, position size, and qualification gates. The LLM (OpenAI) explains pre-computed evidence only; it never alters trade numbers.

## What it does

Given today's end-of-day market data for the NIFTY 50 universe, TAA answers:

> Are there any technically valid trades today, and if so, what are the exact parameters?

**NO TRADE** is a valid and expected outcome.

## Architecture

```
Market Data → Normalizer → TA Engine → Qualification Gates → Trade Plan → [Backtest | Streamlit | LLM]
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
│   └── nifty50.csv      # Universe constituents
├── data/                # Data loaders, normalizer, cache
├── patterns/            # Candlesticks, trend, S/R, Dow
├── indicators/          # RSI, MACD, moving averages
├── strategy/            # Scanner, qualification, risk
├── backtest/            # Historical validation (mandatory gate)
├── llm/                 # OpenAI analyst (explanation only)
├── models/              # Pydantic schemas
└── tests/
```

## Milestones

| # | Milestone | Status |
|---|-----------|--------|
| 0 | Repo bootstrap + plan | Done |
| 1 | Strategy specification (`strategy.yaml`, models) | Done |
| 2 | Market data layer (pluggable loader) | Done |
| 3 | Technical analysis engine | Done |
| 4 | Trade qualification + scanner | Done |
| 5 | Backtesting (validation gate) | Done |
| 6 | Streamlit UI | Done |
| 7 | OpenAI analyst layer | Done |

See [PLAN.md](PLAN.md) for full story-level breakdown.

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

# Streamlit UI
uv run streamlit run app.py
```

### Family launcher (same Mac, no terminal)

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
````
