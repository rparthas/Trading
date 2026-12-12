"""Stage 2 — Fetch missing market data.

Given a session date and a universe of symbols, this stage ensures that
OHLCV data for each symbol is available in the cache up to the session
date.  It uses the project's cached data loader which fetches from the
configured provider (yfinance by default) and writes merged parquet
files.
"""

from datetime import date
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FutureTimeout
from time import monotonic
from typing import Any

import pandas as pd

from config import load_strategy, load_universe
from data.loader import get_loader


def _lookback_start(session_date: date, lookback_months: int) -> date:
    """Calculate start date for lookback window using calendar-month offset."""
    try:
        import pandas as pd

        return (pd.Timestamp(session_date) - pd.DateOffset(months=lookback_months)).date()
    except Exception:
        return date(session_date.year, max(1, session_date.month - lookback_months), 1)


def fetch_missing_market_data(
    session_date: date,
    *,
    symbols: list[str] | None = None,
    cfg: dict | None = None,
    use_cache: bool = True,
    loader=None,
) -> dict[str, Any]:
    """Fetch missing OHLCV data for the universe up to *session_date*.

    Parameters
    ----------
    session_date:
        The trading session date for which data must be available.
    symbols:
        Optional list of symbols.  If omitted, the universe from config
        is used.
    cfg:
        Optional strategy configuration.  If omitted, the global config
        is loaded.
    use_cache:
        Whether to use the cached data loader (default ``True``).

    Returns
    -------
    dict
        Mapping with keys:
        - ``session_date``: the input session date
        - ``data``: ``dict`` mapping symbol → ``pd.DataFrame`` (empty
          frame if unavailable)
        - ``fetched``: list of symbols for which data was obtained
        - ``errors``: list of ``(symbol, error_message)`` tuples for
          failed fetches
    """
    cfg = cfg or load_strategy()
    symbols = symbols or load_universe()

    lookback = cfg.get("timeframe", {}).get("lookback_months", 12)
    start = _lookback_start(session_date, lookback)

    loader = loader or get_loader(use_cache=use_cache)

    data_cfg = cfg.get("data", {})
    request_timeout = max(0.001, float(data_cfg.get("request_timeout_seconds", 30)))
    stage_timeout = max(0.001, float(data_cfg.get("stage_timeout_seconds", 300)))
    retries = max(0, int(data_cfg.get("retries", 1)))
    deadline = monotonic() + stage_timeout

    fetched: list[str] = []
    errors: list[tuple[str, str]] = []
    data: dict[str, pd.DataFrame] = {}

    for sym in symbols:
        data[sym] = pd.DataFrame()
        for attempt in range(retries + 1):
            remaining = deadline - monotonic()
            if remaining <= 0:
                errors.append((sym, "stage deadline exceeded"))
                break
            executor = ThreadPoolExecutor(max_workers=1)
            future = executor.submit(loader.load_ohlcv, sym, start, session_date)
            try:
                df = future.result(timeout=min(request_timeout, remaining))
            except FutureTimeout:
                future.cancel()
                executor.shutdown(wait=False, cancel_futures=True)
                if attempt == retries or monotonic() >= deadline:
                    errors.append((sym, "request deadline exceeded"))
                    break
                continue
            except Exception as exc:  # noqa: BLE001
                executor.shutdown(wait=False, cancel_futures=True)
                if attempt == retries:
                    errors.append((sym, str(exc)))
                continue
            else:
                executor.shutdown(wait=False, cancel_futures=True)
                if df is not None and not df.empty:
                    fetched.append(sym)
                    data[sym] = df
                else:
                    errors.append((sym, "provider returned no data"))
                break

    if errors:
        from data.db import AuditEventRepository, get_db
        audit = AuditEventRepository(get_db())
        for symbol, reason in errors:
            audit.record(event_type="market_data_fetch_failure", entity_type="symbol",
                         entity_id=symbol, details=f"{session_date.isoformat()}: {reason}")

    return {
        "session_date": session_date,
        "data": data,
        "fetched": fetched,
        "errors": errors,
        "failed": bool(errors) and not fetched,
    }
