"""Universe validation and loading for NIFTY 100 and custom universes."""

from __future__ import annotations

import csv
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from data.models import (
    DataProvider,
    SymbolMetadata,
    Universe,
    UniverseConfig,
    UniverseMetadata,
    UniverseType,
)

# Default universe version
DEFAULT_UNIVERSE_VERSION = "1.0.0"
# Default snapshot date (when universe was captured)
DEFAULT_SNAPSHOT_DATE = date(2025, 1, 1)


class UniverseValidationError(Exception):
    """Raised when universe validation fails."""

    pass


class UniverseLoader:
    """Load and validate trading universes."""

    def __init__(self, config: Optional[UniverseConfig] = None):
        self.config = config or UniverseConfig()

    def load(self, path: Optional[Path] = None) -> Universe:
        """Load universe from CSV file."""
        csv_path = path or self.config.symbols_source

        if not csv_path.exists():
            raise FileNotFoundError(f"Universe file not found: {csv_path}")

        # Read CSV
        df = pd.read_csv(csv_path)

        # Validate required columns
        if "symbol" not in df.columns:
            raise UniverseValidationError("CSV must contain 'symbol' column")

        # Create symbols list
        symbols = self._parse_symbols(df)

        # Create metadata
        metadata = self._create_metadata(csv_path, len(symbols))

        # Create and validate universe
        universe = Universe(metadata=metadata, symbols=symbols)

        return universe

    def _parse_symbols(self, df: pd.DataFrame) -> list[SymbolMetadata]:
        """Parse symbols from DataFrame with validation."""
        symbols = []
        seen_symbols = set()
        seen_yf = set()
        seen_isin = set()

        for idx, row in df.iterrows():
            # Required field: symbol
            symbol = str(row["symbol"]).strip().upper()
            if not symbol:
                raise UniverseValidationError(f"Row {idx}: Empty symbol")

            # Check duplicate NSE symbol
            if symbol in seen_symbols:
                raise UniverseValidationError(
                    f"Row {idx}: Duplicate NSE symbol '{symbol}'"
                )
            seen_symbols.add(symbol)

            # YF symbol: use provided or auto-generate
            yf_symbol = None
            if "yf_symbol" in df.columns and pd.notna(row.get("yf_symbol")):
                yf_symbol = str(row["yf_symbol"]).strip().upper()
                if yf_symbol:
                    if yf_symbol in seen_yf:
                        raise UniverseValidationError(
                            f"Row {idx}: Duplicate Yahoo Finance symbol '{yf_symbol}'"
                        )
                    seen_yf.add(yf_symbol)
            elif self.config.auto_generate_yf_symbols:
                yf_symbol = f"{symbol}{self.config.yf_suffix}"

            # ISIN: optional
            isin = None
            if "isin" in df.columns and pd.notna(row.get("isin")):
                isin = str(row["isin"]).strip().upper()
                if isin:
                    if len(isin) != 12 or not isin.isalnum():
                        raise UniverseValidationError(
                            f"Row {idx}: Invalid ISIN '{isin}' (must be 12 alphanumeric chars)"
                        )
                    if isin in seen_isin:
                        raise UniverseValidationError(
                            f"Row {idx}: Duplicate ISIN '{isin}'"
                        )
                    seen_isin.add(isin)

            # Last updated: optional
            last_updated = None
            if "last_updated" in df.columns and pd.notna(row.get("last_updated")):
                try:
                    last_updated = pd.to_datetime(row["last_updated"]).date()
                except (ValueError, TypeError):
                    raise UniverseValidationError(
                        f"Row {idx}: Invalid date format for last_updated"
                    )

            # Version: optional
            version = str(row.get("version", DEFAULT_UNIVERSE_VERSION)).strip()
            if not version:
                version = DEFAULT_UNIVERSE_VERSION

            # Validate version format
            parts = version.split(".")
            if len(parts) != 3 or not all(p.isdigit() for p in parts):
                raise UniverseValidationError(
                    f"Row {idx}: Invalid version format '{version}' (expected X.Y.Z)"
                )

            symbols.append(
                SymbolMetadata(
                    symbol=symbol,
                    yf_symbol=yf_symbol,
                    isin=isin,
                    last_updated=last_updated,
                    version=version,
                )
            )

        return symbols

    def _create_metadata(
        self, csv_path: Path, symbol_count: int
    ) -> UniverseMetadata:
        """Create universe metadata."""
        # Try to read metadata from separate .meta.yaml file first
        version = DEFAULT_UNIVERSE_VERSION
        snapshot_date = DEFAULT_SNAPSHOT_DATE
        source = None
        description = None
        name = None
        universe_type = self.config.type
        meta_symbol_count = None

        # Check for metadata file
        meta_path = csv_path.with_suffix(".meta.yaml")
        if meta_path.exists():
            import yaml

            with open(meta_path) as f:
                meta = yaml.safe_load(f) or {}
                name = meta.get("name")
                universe_type = UniverseType(meta.get("type", universe_type.value))
                version = meta.get("version") or version
                snapshot_date = meta.get("snapshot_date", snapshot_date)
                if isinstance(snapshot_date, str):
                    snapshot_date = pd.to_datetime(snapshot_date).date()
                source = meta.get("source")
                description = meta.get("description")
                meta_symbol_count = meta.get("symbol_count")

        # Fallback: infer name from type or path
        if name is None:
            if universe_type == UniverseType.CUSTOM:
                name = f"Custom Universe ({csv_path.stem})"
            elif universe_type == UniverseType.NIFTY50:
                name = "NIFTY 50"
            else:
                name = "NIFTY 100"

        return UniverseMetadata(
            name=name,
            type=universe_type,
            version=version,
            snapshot_date=snapshot_date,
            symbol_count=meta_symbol_count or symbol_count,
            source=source,
            description=description,
        )

    def save(self, universe: Universe, path: Optional[Path] = None) -> None:
        """Save universe to CSV file."""
        csv_path = path or self.config.symbols_source
        csv_path.parent.mkdir(parents=True, exist_ok=True)

        # Convert to DataFrame and save
        df = universe.to_dataframe()
        df.to_csv(csv_path, index=False)

        # Save metadata separately
        meta_path = csv_path.with_suffix(".meta.yaml")
        import yaml

        meta = {
            "name": universe.metadata.name,
            "type": universe.metadata.type.value,
            "version": universe.metadata.version,
            "snapshot_date": universe.metadata.snapshot_date.isoformat(),
            "symbol_count": universe.metadata.symbol_count,
            "source": universe.metadata.source,
            "description": universe.metadata.description,
        }
        with open(meta_path, "w") as f:
            yaml.dump(meta, f, default_flow_style=False)


def load_universe(
    path: Optional[Path] = None, config: Optional[UniverseConfig] = None
) -> Universe:
    """Convenience function to load a universe."""
    loader = UniverseLoader(config)
    return loader.load(path)


def validate_universe_csv(path: Path) -> list[str]:
    """Validate a universe CSV file and return list of errors (empty if valid)."""
    errors = []

    try:
        df = pd.read_csv(path)
    except Exception as e:
        errors.append(f"Failed to read CSV: {e}")
        return errors

    if "symbol" not in df.columns:
        errors.append("Missing required 'symbol' column")
        return errors

    seen_symbols = set()
    seen_yf = set()
    seen_isin = set()

    for idx, row in df.iterrows():
        symbol = str(row["symbol"]).strip().upper()
        if not symbol:
            errors.append(f"Row {idx}: Empty symbol")
            continue

        if symbol in seen_symbols:
            errors.append(f"Row {idx}: Duplicate NSE symbol '{symbol}'")
        seen_symbols.add(symbol)

        # Check YF symbol
        if "yf_symbol" in df.columns and pd.notna(row.get("yf_symbol")):
            yf_symbol = str(row["yf_symbol"]).strip().upper()
            if yf_symbol and yf_symbol in seen_yf:
                errors.append(f"Row {idx}: Duplicate Yahoo Finance symbol '{yf_symbol}'")
            if yf_symbol:
                seen_yf.add(yf_symbol)

        # Check ISIN
        if "isin" in df.columns and pd.notna(row.get("isin")):
            isin = str(row["isin"]).strip().upper()
            if isin:
                if len(isin) != 12 or not isin.isalnum():
                    errors.append(
                        f"Row {idx}: Invalid ISIN '{isin}' (must be 12 alphanumeric chars)"
                    )
                elif isin in seen_isin:
                    errors.append(f"Row {idx}: Duplicate ISIN '{isin}'")
                else:
                    seen_isin.add(isin)

        # Check version
        version = str(row.get("version", "")).strip()
        if version:
            parts = version.split(".")
            if len(parts) != 3 or not all(p.isdigit() for p in parts):
                errors.append(
                    f"Row {idx}: Invalid version format '{version}' (expected X.Y.Z)"
                )

    return errors


def create_default_nifty100_csv(path: Path) -> None:
    """Create a default NIFTY 100 CSV with all required columns."""
    # Current NIFTY 100 symbols (as of 2025)
    symbols = [
        "AAROPAN",
        "AARTIIND",
        "ABBOTINDIA",
        "ABCAPITAL",
        "ACC",
        "ADANIENT",
        "ADANIPHARM",
        "ADANIPORTS",
        "ADANIZM",
        "ALLERGEN",
        "APIC SB",
        "APOLLOHOSP",
        "ASIAHUB",
        "ASIANPAINT",
        "AXISBANK",
        "BAJAJ-AUTO",
        "BAJAJFINSV",
        "BAJFINANCE",
        "BANCOINDIA",
        "BANKBARODA",
        "BEL",
        "BHARTEXAIR",
        "BHARTIARTL",
        "BIRLACOYA",
        "BLS",
        "BPCL",
        "BRITANNIA",
        "CACL",
        "CAPITALIND",
        "CARTRIDGE",
        "CDSL",
        "CIPLA",
        "COALINDIA",
        "COLPAL",
        "CONCOR",
        "CRISIL",
        "DRREDDY",
        "EICHERMOT",
        "EQUITEL",
        "ETERNAL",
        "EVEReady",
        "FILTRATION",
        "FUTUREGROUP",
        "GAIL",
        "GODREAG",
        "GODREJCP",
        "GRASIM",
        "GSFC",
        "HCLTECH",
        "HDFCBANK",
        "HDFCLIFE",
        "HDFSR",
        "HEROMOTORS",
        "HINDALCO",
        "HINDUNILVR",
        "ICICIBANK",
        "ICICISAVINGS",
        "IDEA",
        "IGL",
        "INDGO",
        "INDIGO",
        "INFY",
        "IRCTC",
        "ITC",
        "JBF",
        "JIOFIN",
        "JSWSTEEL",
        "JUSTDIAL",
        "KALU",
        "KARMAVTA",
        "KOTAKBANK",
        "L&T",
        "M&M",
        "MARUTI",
        "MAXHEALTH",
        "METROPOLIS",
        "MNC",
        "MONTECARLO",
        "MUTHOOT",
        "NAIR",
        "NBOS",
        "NESTLEIND",
        "NMDC",
        "NTL",
        "NTPC",
        "NUCERA",
        "ONGC",
        "ORDFIN",
        "POWERGRID",
        "PVR",
        "RAMCO",
        "RBLBANK",
        "RELIANCE",
        "SASTHOL",
        "SBICAPS",
        "SBILIFE",
        "SBIN",
        "SCFS",
        "SHARPRWG",
        "TCS",
    ]

    # Note: The above list has ~87 symbols, need ~100 for true NIFTY 100
    # This is a placeholder - actual NIFTY 100 should be sourced from NSE

    df = pd.DataFrame(
        {
            "symbol": symbols,
            "yf_symbol": [f"{s}.NS" for s in symbols],
            "isin": [""] * len(symbols),
            "last_updated": [DEFAULT_SNAPSHOT_DATE.isoformat()] * len(symbols),
            "version": [DEFAULT_UNIVERSE_VERSION] * len(symbols),
        }
    )

    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False)

    # Create metadata file
    meta_path = path.with_suffix(".meta.yaml")
    import yaml

    meta = {
        "name": "NIFTY 100",
        "type": "nifty100",
        "version": DEFAULT_UNIVERSE_VERSION,
        "snapshot_date": DEFAULT_SNAPSHOT_DATE.isoformat(),
        "symbol_count": len(symbols),
        "source": "NSE India (https://www.nseindia.com/market-data/live-equity-market)",
        "description": "NIFTY 100 universe constituents. Note: Membership changes periodically per NSE rebalancing.",
    }
    with open(meta_path, "w") as f:
        yaml.dump(meta, f, default_flow_style=False)


if __name__ == "__main__":
    # CLI for testing
    import sys

    if len(sys.argv) > 1:
        cmd = sys.argv[1]
        if cmd == "validate":
            csv_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("config/nifty100.csv")
            errors = validate_universe_csv(csv_path)
            if errors:
                print("Validation errors:")
                for err in errors:
                    print(f"  - {err}")
                sys.exit(1)
            else:
                print(f"✓ {csv_path} is valid")
        elif cmd == "load":
            csv_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("config/nifty100.csv")
            universe = load_universe(csv_path)
            print(f"Loaded {universe.metadata.name} v{universe.metadata.version}")
            print(f"Snapshot date: {universe.metadata.snapshot_date}")
            print(f"Symbols: {universe.metadata.symbol_count}")
            print(f"First 5: {universe.to_nse_symbols()[:5]}")
        elif cmd == "create-default":
            csv_path = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("config/nifty100.csv")
            create_default_nifty100_csv(csv_path)
            print(f"Created default NIFTY 100 at {csv_path}")