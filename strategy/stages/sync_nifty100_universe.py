"""Stage 0 — Synchronize NIFTY 100 universe with latest NSE index constituents.

Fetches the current NIFTY 100 list from NSE and adds any new symbols to the
local universe CSV. Never removes existing symbols — only appends new ones.
This ensures historical backtests continue to work with the universe as it
existed at each point in time.

The stage is idempotent and safe to run repeatedly.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import pandas as pd
import requests

from config import load_strategy
from data.universe import load_universe, validate_universe_csv, create_default_nifty100_csv


NSE_NIFTY100_URL = "https://www.niftyindices.com/IndexConstituent/ind_nifty100list.csv"


def _fetch_nse_nifty100() -> list[str] | None:
    """Fetch current NIFTY 100 constituents from NSE.

    Returns list of symbols or None if fetch fails.
    """
    try:
        response = requests.get(NSE_NIFTY100_URL, timeout=30)
        response.raise_for_status()
        df = pd.read_csv(pd.io.common.StringIO(response.text))
        # NSE CSV typically has a 'Symbol' column
        if "Symbol" in df.columns:
            symbols = df["Symbol"].dropna().astype(str).str.strip().str.upper().tolist()
            return [s for s in symbols if s]
    except Exception:
        # Network issues, format changes, etc. — return None to skip update
        pass
    return None


def _get_local_symbols(csv_path: Path) -> set[str]:
    """Get set of symbols currently in local CSV."""
    if not csv_path.exists():
        return set()
    try:
        df = pd.read_csv(csv_path)
        if "symbol" in df.columns:
            return set(df["symbol"].dropna().astype(str).str.strip().str.upper().tolist())
    except Exception:
        pass
    return set()


def sync_nifty100_universe(
    session_date: date,
    *,
    csv_path: Path | None = None,
    cfg: dict | None = None,
) -> dict[str, Any]:
    """Sync local NIFTY 100 universe with NSE's current constituents.

    Parameters
    ----------
    session_date:
        Trading session date (used for metadata).
    csv_path:
        Path to universe CSV. Defaults to config/nifty100.csv.
    cfg:
        Optional configuration dict.

    Returns
    -------
    dict
        {
            "session_date": session_date,
            "synced": bool,                    # True if sync was attempted
            "source": "nse" | "fallback",      # Where symbols came from
            "total_before": int,               # Symbols before sync
            "total_after": int,                # Symbols after sync
            "added": list[str],                # New symbols added
            "errors": list[str],               # Any error messages
        }
    """
    cfg = cfg or load_strategy()
    universe_cfg = cfg.get("universe", {})
    csv_path = csv_path or Path(universe_cfg.get("symbols_source", "config/nifty100.csv"))
    if not csv_path.is_absolute():
        csv_path = Path(__file__).parent.parent.parent / csv_path

    errors: list[str] = []
    added: list[str] = []

    # Get existing symbols
    existing_symbols = _get_local_symbols(csv_path)
    total_before = len(existing_symbols)

    # If no local universe exists, create default
    if total_before == 0:
        create_default_nifty100_csv(csv_path)
        existing_symbols = _get_local_symbols(csv_path)
        total_before = len(existing_symbols)
        errors.append("No local universe found — created default")

    # Fetch current NSE constituents
    nse_symbols = _fetch_nse_nifty100()

    if nse_symbols:
        source = "nse"
        new_symbols = [s for s in nse_symbols if s not in existing_symbols]

        if new_symbols:
            # Append new symbols to CSV
            df_existing = pd.read_csv(csv_path)
            new_rows = pd.DataFrame({
                "symbol": new_symbols,
                "yf_symbol": [f"{s}.NS" for s in new_symbols],
                "isin": [""] * len(new_symbols),
                "last_updated": [session_date.isoformat()] * len(new_symbols),
                "version": ["1.0.0"] * len(new_symbols),
            })
            df_combined = pd.concat([df_existing, new_rows], ignore_index=True)
            df_combined.to_csv(csv_path, index=False)
            added = new_symbols
            errors.append(f"Added {len(new_symbols)} new NIFTY 100 symbols from NSE")
        else:
            errors.append("No new symbols to add — local universe is current")
    else:
        # Fallback: use hardcoded list from data/universe.py
        source = "fallback"
        from data.universe import NIFTY100_SYMBOLS
        new_symbols = [s for s in NIFTY100_SYMBOLS if s not in existing_symbols]

        if new_symbols:
            df_existing = pd.read_csv(csv_path)
            new_rows = pd.DataFrame({
                "symbol": new_symbols,
                "yf_symbol": [f"{s}.NS" for s in new_symbols],
                "isin": [""] * len(new_symbols),
                "last_updated": [session_date.isoformat()] * len(new_symbols),
                "version": ["1.0.0"] * len(new_symbols),
            })
            df_combined = pd.concat([df_existing, new_rows], ignore_index=True)
            df_combined.to_csv(csv_path, index=False)
            added = new_symbols
            errors.append(f"Added {len(new_symbols)} symbols from fallback list (NSE fetch failed)")
        else:
            errors.append("No new symbols to add — local universe is current")

    total_after = total_before + len(added)

    # Validate the updated CSV
    validation_errors = validate_universe_csv(csv_path)
    if validation_errors:
        errors.extend([f"Validation: {e}" for e in validation_errors])

    return {
        "session_date": session_date.isoformat(),
        "synced": True,
        "source": source,
        "total_before": total_before,
        "total_after": total_after,
        "added": added,
        "errors": errors,
    }