# Universe Management

This document describes the NIFTY 100 universe validation and custom universe loading system.

## Overview

The `data/universe.py` module provides a robust system for managing trading universes with:

- Symbol validation (uniqueness, format, canonical NSE symbols)
- Version tracking and snapshot dates
- Custom universe loading from CSV
- Preservation of historical membership awareness

## Key Components

### Universe Class (`data/universe.py`)

The `Universe` class represents a complete trading universe with:

- `metadata: UniverseMetadata` - Universe-level metadata
- `symbols: list[SymbolMetadata]` - Individual symbol data

**Key methods:**

```python
def get_symbol(symbol: str) -> Optional[SymbolMetadata]:
    """Get symbol metadata by NSE symbol (case-insensitive)."""

def get_yf_symbol(symbol: str) -> Optional[str]:
    """Get Yahoo Finance symbol for NSE symbol."""

def to_nse_symbols() -> list[str]:
    """Get list of NSE symbols."""

def to_yf_symbols() -> list[str]:
    """Get list of Yahoo Finance symbols."""

def to_dataframe() -> pd.DataFrame:
    """Convert to pandas DataFrame for CSV export."""
```

### SymbolMetadata Model (`data/models.py`)

Metadata for a single symbol:

| Field | Type | Description |
|-------|------|-------------|
| `symbol` | str | Canonical NSE symbol (e.g., RELIANCE, BAJAJ-AUTO) |
| `yf_symbol` | Optional[str] | Yahoo Finance symbol (e.g., RELIANCE.NS) |
| `isin` | Optional[str] | ISIN code (12-character alphanumeric) |
| `last_updated` | Optional[date] | Date metadata was last verified |
| `version` | str | Version of this symbol's metadata (X.Y.Z format) |

### UniverseMetadata Model (`data/models.py`)

Metadata for the entire universe:

| Field | Type | Description |
|-------|------|-------------|
| `name` | str | Universe name (e.g., "NIFTY 100") |
| `type` | UniverseType | Universe type (nifty50, nifty100, custom) |
| `version` | str | Universe version (semantic versioning) |
| `snapshot_date` | date | Date when membership was captured |
| `symbol_count` | int | Number of symbols |
| `source` | Optional[str] | Source URL or description |
| `description` | Optional[str] | Additional notes |

## CSV Format

The universe CSV file format:

```csv
symbol,yf_symbol,isin,last_updated,version
RELIANCE,RELIANCE.NS,INE002A01018,2025-01-01,1.0.0
TCS,TCS.NS,INE467B01029,2025-01-01,1.0.0
```

**Columns:**

- `symbol` **(required)**: NSE symbol
- `yf_symbol` (optional): Yahoo Finance symbol. If omitted, auto-generated as `{symbol}.NS`
- `isin` (optional): ISIN code (must be 12 alphanumeric chars if provided)
- `last_updated` (optional): Date in YYYY-MM-DD format
- `version` (optional): Semantic version X.Y.Z (defaults to 1.0.0)

## Validation Rules

### Symbol Validation

1. **Format**: Symbols are normalized to uppercase with whitespace stripped
2. **Uniqueness**: No duplicate NSE symbols allowed
3. **YF Symbol**: No duplicate Yahoo Finance symbols allowed
4. **ISIN**: Must be exactly 12 alphanumeric characters if provided
5. **Version**: Must follow semantic versioning (X.Y.Z)

### Error Handling

- `UniverseValidationError`: Raised when validation fails
- `FileNotFoundError`: Raised when CSV file doesn't exist
- Detailed error messages include row index for debugging

## Usage Examples

### Loading the Default Universe

```python
from data.universe import load_universe

universe = load_universe()
print(f"Loaded {universe.metadata.name} v{universe.metadata.version}")
print(f"Symbols: {universe.metadata.symbol_count}")
print(f"Snapshot: {universe.metadata.snapshot_date}")
```

### Loading a Custom Universe

```python
from pathlib import Path
from data.universe import load_universe, UniverseConfig, UniverseType

# Custom universe
config = UniverseConfig(type=UniverseType.CUSTOM)
universe = load_universe(path=Path("config/my_custom_universe.csv"), config=config)
```

### Getting Symbol Information

```python
# Get NSE symbol metadata
reliance_meta = universe.get_symbol("RELIANCE")
if reliance_meta:
    print(f"YF Symbol: {reliance_meta.yf_symbol}")
    print(f"ISIN: {reliance_meta.isin}")

# Get just the YF symbol
yf_sym = universe.get_yf_symbol("RELIANCE")  # Returns "RELIANCE.NS"
```

### Validating a CSV File

```python
from data.universe import validate_universe_csv

errors = validate_universe_csv(Path("config/nifty100.csv"))
if errors:
    print("Validation errors:")
    for err in errors:
        print(f"  - {err}")
else:
    print("CSV is valid!")
```

### Creating a New Universe

```python
from data.universe import UniverseLoader, Universe, UniverseMetadata
from data.models import SymbolMetadata, UniverseType
from datetime import date

# Create metadata
meta = UniverseMetadata(
    name="My Custom Universe",
    type=UniverseType.CUSTOM,
    version="1.0.0",
    snapshot_date=date.today(),
    symbol_count=2,
    source="Manual curation",
    description="My first custom universe",
)

# Create symbols
symbols = [
    SymbolMetadata(symbol="RELIANCE", yf_symbol="RELIANCE.NS"),
    SymbolMetadata(symbol="TCS", yf_symbol="TCS.NS"),
]

# Create universe (validates internally)
universe = Universe(metadata=meta, symbols=symbols)

# Save to CSV
loader = UniverseLoader()
loader.save(universe, Path("config/my_universe.csv"))
```

## Historical Membership Awareness

**Important**: The universe system does not assume that current membership represents historical membership. Each universe version should be:

1. Captured with a specific `snapshot_date`
2. Versioned independently
3. Stored as a separate file (e.g., `nifty100_2025q1.csv`, `nifty100_2025q2.csv`)

This allows for proper backtesting across different time periods with the appropriate universe composition.

## Backward Compatibility

The legacy `load_universe()` function in `config/__init__.py` returns a simple list of symbols for backward compatibility:

```python
from config import load_universe

# Returns list[str] for legacy code
symbols = load_universe()
```

For new code, use `data.universe.load_universe()` which returns a full `Universe` object with metadata.

## CLI Usage

The module can be run as a script for validation and inspection:

```bash
# Validate default universe
python -m data.universe validate

# Validate custom file
python -m data.universe validate config/my_universe.csv

# Load and display
python -m data.universe load

# Load custom file
python -m data.universe load config/my_universe.csv

# Create default NIFTY 100
python -m data.universe create-default
```

## Testing

Run the universe tests:

```bash
uv run pytest tests/test_universe.py -v
```

Tests cover:
- Symbol metadata validation
- Universe metadata validation
- Universe model validation (duplicates, mismatches)
- Universe loading from CSV
- CSV validation function
- Roundtrip save/load
- Default NIFTY 100 creation