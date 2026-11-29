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