"""Data models for universe/symbol management."""

from datetime import date
from enum import Enum
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DataProvider(str, Enum):
    """Market data provider identifiers."""

    YFINANCE = "yfinance"
    NSE = "nse"
    MANUAL = "manual"


class UniverseType(str, Enum):
    """Universe type identifiers."""

    NIFTY50 = "nifty50"
    NIFTY100 = "nifty100"
    CUSTOM = "custom"


class SymbolMetadata(BaseModel):
    """Metadata for a single symbol in the universe."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    symbol: str = Field(
        description="Canonical NSE symbol (e.g., RELIANCE, BAJAJ-AUTO)"
    )
    yf_symbol: Optional[str] = Field(
        default=None,
        description="Yahoo Finance symbol (e.g., RELIANCE.NS, BAJAJ-AUTO.NS)",
    )
    isin: Optional[str] = Field(
        default=None,
        description="ISIN code (12-character alphanumeric)",
    )
    last_updated: Optional[date] = Field(
        default=None,
        description="Date this symbol metadata was last verified",
    )
    version: str = Field(
        default="1.0.0",
        description="Version of this symbol's metadata entry",
    )

    @field_validator("symbol", mode="before")
    @classmethod
    def _normalize_symbol(cls, v: str) -> str:
        """Normalize NSE symbol: strip whitespace, uppercase."""
        if v is None:
            return v
        return v.strip().upper()

    @field_validator("yf_symbol", mode="before")
    @classmethod
    def _normalize_yf_symbol(cls, v: Optional[str]) -> Optional[str]:
        """Normalize Yahoo Finance symbol."""
        if v is None or v == "":
            return None
        return v.strip().upper()

    @field_validator("isin", mode="before")
    @classmethod
    def _normalize_isin(cls, v: Optional[str]) -> Optional[str]:
        """Normalize ISIN: strip whitespace, uppercase."""
        if v is None or v == "":
            return None
        v = v.strip().upper()
        if v and len(v) != 12:
            raise ValueError("ISIN must be exactly 12 characters")
        if v and not v.isalnum():
            raise ValueError("ISIN must be alphanumeric")
        return v

    @field_validator("version")
    @classmethod
    def _validate_version(cls, v: str) -> str:
        """Validate semantic version format."""
        parts = v.split(".")
        if len(parts) != 3:
            raise ValueError("Version must be in format X.Y.Z")
        for part in parts:
            if not part.isdigit():
                raise ValueError("Version parts must be numeric")
        return v


class UniverseMetadata(BaseModel):
    """Metadata for the entire universe."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    name: str = Field(description="Universe name (e.g., NIFTY 100)")
    type: UniverseType = Field(description="Universe type")
    version: str = Field(description="Universe version (semantic versioning)")
    snapshot_date: date = Field(
        description="Date when universe membership was captured"
    )
    symbol_count: int = Field(ge=0, description="Number of symbols in universe")
    source: Optional[str] = Field(
        default=None, description="Source of universe data (e.g., NSE website URL)"
    )
    description: Optional[str] = Field(default=None, description="Additional notes")

    @field_validator("version")
    @classmethod
    def _validate_version(cls, v: str) -> str:
        """Validate semantic version format."""
        parts = v.split(".")
        if len(parts) != 3:
            raise ValueError("Version must be in format X.Y.Z")
        for part in parts:
            if not part.isdigit():
                raise ValueError("Version parts must be numeric")
        return v


class UniverseConfig(BaseModel):
    """Configuration for universe loading."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    type: UniverseType = Field(default=UniverseType.NIFTY100)
    symbols_source: Path = Field(default_factory=lambda: Path("config/nifty100.csv"))
    auto_generate_yf_symbols: bool = Field(
        default=True,
        description="Auto-generate Yahoo Finance symbols by appending .NS",
    )
    yf_suffix: str = Field(default=".NS", description="Yahoo Finance symbol suffix")


class Universe(BaseModel):
    """Complete universe with metadata and symbols."""

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    metadata: UniverseMetadata
    symbols: list[SymbolMetadata]

    @model_validator(mode="after")
    def _validate_consistency(self) -> "Universe":
        """Validate universe consistency."""
        # Check symbol count matches
        if self.metadata.symbol_count != len(self.symbols):
            raise ValueError(
                f"Symbol count mismatch: metadata says {self.metadata.symbol_count}, "
                f"but {len(self.symbols)} symbols provided"
            )

        # Check for duplicate symbols
        symbol_set = set()
        for sym in self.symbols:
            if sym.symbol in symbol_set:
                raise ValueError(f"Duplicate symbol: {sym.symbol}")
            symbol_set.add(sym.symbol)

        # Check for duplicate yf_symbols (if provided)
        yf_set = set()
        for sym in self.symbols:
            if sym.yf_symbol:
                if sym.yf_symbol in yf_set:
                    raise ValueError(f"Duplicate Yahoo Finance symbol: {sym.yf_symbol}")
                yf_set.add(sym.yf_symbol)

        # Check for duplicate ISINs (if provided)
        isin_set = set()
        for sym in self.symbols:
            if sym.isin:
                if sym.isin in isin_set:
                    raise ValueError(f"Duplicate ISIN: {sym.isin}")
                isin_set.add(sym.isin)

        return self

    def get_symbol(self, symbol: str) -> Optional[SymbolMetadata]:
        """Get symbol metadata by NSE symbol."""
        for sym in self.symbols:
            if sym.symbol == symbol.upper():
                return sym
        return None

    def get_yf_symbol(self, symbol: str) -> Optional[str]:
        """Get Yahoo Finance symbol for NSE symbol."""
        meta = self.get_symbol(symbol)
        return meta.yf_symbol if meta else None

    def to_nse_symbols(self) -> list[str]:
        """Get list of NSE symbols."""
        return [sym.symbol for sym in self.symbols]

    def to_yf_symbols(self) -> list[str]:
        """Get list of Yahoo Finance symbols (filters None)."""
        return [sym.yf_symbol for sym in self.symbols if sym.yf_symbol]

    def to_dataframe(self) -> "pd.DataFrame":
        """Convert to pandas DataFrame for CSV export."""
        import pandas as pd

        rows = []
        for sym in self.symbols:
            rows.append(
                {
                    "symbol": sym.symbol,
                    "yf_symbol": sym.yf_symbol or "",
                    "isin": sym.isin or "",
                    "last_updated": sym.last_updated.isoformat()
                    if sym.last_updated
                    else "",
                    "version": sym.version,
                }
            )
        return pd.DataFrame(rows)

    @classmethod
    def from_dataframe(cls, df: "pd.DataFrame", metadata: UniverseMetadata) -> "Universe":
        """Create Universe from DataFrame."""
        symbols = []
        for _, row in df.iterrows():
            sym = SymbolMetadata(
                symbol=row["symbol"],
                yf_symbol=row["yf_symbol"] if row.get("yf_symbol") else None,
                isin=row["isin"] if row.get("isin") else None,
                last_updated=pd.to_datetime(row["last_updated"]).date()
                if row.get("last_updated")
                else None,
                version=row.get("version", "1.0.0"),
            )
            symbols.append(sym)
        return cls(metadata=metadata, symbols=symbols)


# Type alias for convenience
from datetime import date as date_type  # noqa: E402