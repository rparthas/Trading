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