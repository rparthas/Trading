"""Tests for universe validation and loading."""

from datetime import date
from pathlib import Path
import tempfile

import pandas as pd
import pytest

from data.universe import (
    Universe,
    UniverseConfig,
    UniverseLoader,
    UniverseMetadata,
    UniverseValidationError,
    load_universe,
    validate_universe_csv,
    create_default_nifty100_csv,
)
from data.models import SymbolMetadata, UniverseType, DataProvider


def test_nse_universe_provider_has_bounded_retry_deadline(monkeypatch):
    from strategy.stages.sync_nifty100_universe import _fetch_nse_nifty100
    import requests
    calls = []
    def unavailable(url, timeout):
        calls.append(timeout)
        raise requests.Timeout("offline")
    monkeypatch.setattr("strategy.stages.sync_nifty100_universe.requests.get", unavailable)
    result = _fetch_nse_nifty100(request_timeout=.01, stage_timeout=.05, retries=1)
    assert result is None
    assert len(calls) == 2
    assert all(timeout <= .01 for timeout in calls)


class TestSymbolMetadata:
    """Tests for SymbolMetadata model."""

    def test_valid_symbol(self):
        """Test creating valid symbol metadata."""
        sym = SymbolMetadata(
            symbol="RELIANCE",
            yf_symbol="RELIANCE.NS",
            isin="INE002A01018",
            last_updated=date(2025, 1, 15),
            version="1.0.0",
        )
        assert sym.symbol == "RELIANCE"
        assert sym.yf_symbol == "RELIANCE.NS"
        assert sym.isin == "INE002A01018"

    def test_symbol_normalization(self):
        """Test symbol normalization (uppercase, strip)."""
        sym = SymbolMetadata(symbol="  reliance  ")
        assert sym.symbol == "RELIANCE"

    def test_yf_symbol_normalization(self):
        """Test Yahoo Finance symbol normalization."""
        sym = SymbolMetadata(symbol="RELIANCE", yf_symbol="  reliance.ns  ")
        assert sym.yf_symbol == "RELIANCE.NS"

    def test_isin_validation(self):
        """Test ISIN validation."""
        # Valid ISIN
        sym = SymbolMetadata(symbol="RELIANCE", isin="INE002A01018")
        assert sym.isin == "INE002A01018"

        # Invalid ISIN - wrong length
        with pytest.raises(ValueError, match="12 characters"):
            SymbolMetadata(symbol="RELIANCE", isin="INE002A0101")

        # Invalid ISIN - non-alphanumeric
        with pytest.raises(ValueError, match="alphanumeric"):
            SymbolMetadata(symbol="RELIANCE", isin="INE002A0101!")

    def test_version_validation(self):
        """Test version format validation."""
        # Valid versions
        SymbolMetadata(symbol="RELIANCE", version="1.0.0")
        SymbolMetadata(symbol="RELIANCE", version="2.5.10")

        # Invalid versions
        with pytest.raises(ValueError, match="X.Y.Z"):
            SymbolMetadata(symbol="RELIANCE", version="1.0")

        with pytest.raises(ValueError, match="numeric"):
            SymbolMetadata(symbol="RELIANCE", version="1.0.a")


class TestUniverseMetadata:
    """Tests for UniverseMetadata model."""

    def test_valid_metadata(self):
        """Test creating valid universe metadata."""
        meta = UniverseMetadata(
            name="NIFTY 100",
            type=UniverseType.NIFTY100,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=100,
            source="NSE India",
            description="Test universe",
        )
        assert meta.name == "NIFTY 100"
        assert meta.symbol_count == 100

    def test_version_validation(self):
        """Test version format validation."""
        with pytest.raises(ValueError, match="X.Y.Z"):
            UniverseMetadata(
                name="Test",
                type=UniverseType.NIFTY100,
                version="1.0",
                snapshot_date=date(2025, 1, 1),
                symbol_count=10,
            )


class TestUniverse:
    """Tests for Universe model."""

    def test_valid_universe(self):
        """Test creating a valid universe."""
        symbols = [
            SymbolMetadata(symbol="RELIANCE", yf_symbol="RELIANCE.NS"),
            SymbolMetadata(symbol="TCS", yf_symbol="TCS.NS"),
        ]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,
        )
        universe = Universe(metadata=meta, symbols=symbols)
        assert len(universe.symbols) == 2
        assert universe.to_nse_symbols() == ["RELIANCE", "TCS"]
        assert universe.to_yf_symbols() == ["RELIANCE.NS", "TCS.NS"]

    def test_duplicate_symbol_rejected(self):
        """Test that duplicate symbols are rejected."""
        symbols = [
            SymbolMetadata(symbol="RELIANCE"),
            SymbolMetadata(symbol="RELIANCE"),
        ]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,
        )
        with pytest.raises(ValueError, match="Duplicate symbol"):
            Universe(metadata=meta, symbols=symbols)

    def test_duplicate_yf_symbol_rejected(self):
        """Test that duplicate YF symbols are rejected."""
        symbols = [
            SymbolMetadata(symbol="RELIANCE", yf_symbol="RELIANCE.NS"),
            SymbolMetadata(symbol="RELIANCE2", yf_symbol="RELIANCE.NS"),
        ]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,
        )
        with pytest.raises(ValueError, match="Duplicate Yahoo Finance symbol"):
            Universe(metadata=meta, symbols=symbols)

    def test_duplicate_isin_rejected(self):
        """Test that duplicate ISINs are rejected."""
        symbols = [
            SymbolMetadata(symbol="RELIANCE", isin="INE002A01018"),
            SymbolMetadata(symbol="TCS", isin="INE002A01018"),
        ]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,
        )
        with pytest.raises(ValueError, match="Duplicate ISIN"):
            Universe(metadata=meta, symbols=symbols)

    def test_symbol_count_mismatch(self):
        """Test that symbol count mismatch is caught."""
        symbols = [SymbolMetadata(symbol="RELIANCE")]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,  # Mismatch!
        )
        with pytest.raises(ValueError, match="Symbol count mismatch"):
            Universe(metadata=meta, symbols=symbols)

    def test_get_symbol(self):
        """Test getting symbol by name."""
        symbols = [SymbolMetadata(symbol="RELIANCE", yf_symbol="RELIANCE.NS")]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=1,
        )
        universe = Universe(metadata=meta, symbols=symbols)

        sym = universe.get_symbol("RELIANCE")
        assert sym is not None
        assert sym.yf_symbol == "RELIANCE.NS"

        sym = universe.get_symbol("reliance")  # case insensitive
        assert sym is not None

        sym = universe.get_symbol("TCS")
        assert sym is None

    def test_get_yf_symbol(self):
        """Test getting YF symbol."""
        symbols = [SymbolMetadata(symbol="RELIANCE", yf_symbol="RELIANCE.NS")]
        meta = UniverseMetadata(
            name="Test",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=1,
        )
        universe = Universe(metadata=meta, symbols=symbols)

        assert universe.get_yf_symbol("RELIANCE") == "RELIANCE.NS"
        assert universe.get_yf_symbol("TCS") is None


class TestUniverseLoader:
    """Tests for UniverseLoader."""

    def test_load_valid_csv(self, tmp_path):
        """Test loading a valid CSV."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE", "TCS"],
                "yf_symbol": ["RELIANCE.NS", "TCS.NS"],
                "isin": ["INE002A01018", "INE467B01029"],
                "last_updated": ["2025-01-01", "2025-01-01"],
                "version": ["1.0.0", "1.0.0"],
            }
        )
        df.to_csv(csv_path, index=False)

        loader = UniverseLoader()
        universe = loader.load(csv_path)

        assert universe.metadata.symbol_count == 2
        assert universe.to_nse_symbols() == ["RELIANCE", "TCS"]

    def test_load_csv_missing_symbol_column(self, tmp_path):
        """Test loading CSV without symbol column fails."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame({"name": ["RELIANCE", "TCS"]})
        df.to_csv(csv_path, index=False)

        loader = UniverseLoader()
        with pytest.raises(UniverseValidationError, match="symbol"):
            loader.load(csv_path)

    def test_load_csv_duplicate_symbols(self, tmp_path):
        """Test loading CSV with duplicate symbols fails."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame(
            {"symbol": ["RELIANCE", "RELIANCE"], "yf_symbol": ["RELIANCE.NS", "RELIANCE.NS"]}
        )
        df.to_csv(csv_path, index=False)

        loader = UniverseLoader()
        with pytest.raises(UniverseValidationError, match="Duplicate NSE symbol"):
            loader.load(csv_path)

    def test_load_csv_invalid_isin(self, tmp_path):
        """Test loading CSV with invalid ISIN fails."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE"],
                "yf_symbol": ["RELIANCE.NS"],
                "isin": ["INVALID"],
            }
        )
        df.to_csv(csv_path, index=False)

        loader = UniverseLoader()
        with pytest.raises(UniverseValidationError, match="Invalid ISIN"):
            loader.load(csv_path)

    def test_auto_generate_yf_symbols(self, tmp_path):
        """Test auto-generation of Yahoo Finance symbols."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE", "TCS"],
                # No yf_symbol column
            }
        )
        df.to_csv(csv_path, index=False)

        config = UniverseConfig(auto_generate_yf_symbols=True, yf_suffix=".NS")
        loader = UniverseLoader(config)
        universe = loader.load(csv_path)

        assert universe.get_yf_symbol("RELIANCE") == "RELIANCE.NS"
        assert universe.get_yf_symbol("TCS") == "TCS.NS"

    def test_save_and_load_roundtrip(self, tmp_path):
        """Test save and load roundtrip."""
        csv_path = tmp_path / "test.csv"

        # Create universe
        symbols = [
            SymbolMetadata(
                symbol="RELIANCE",
                yf_symbol="RELIANCE.NS",
                isin="INE002A01018",
                last_updated=date(2025, 1, 15),
                version="11.0.0",
            ),
            SymbolMetadata(
                symbol="TCS",
                yf_symbol="TCS.NS",
                isin="INE467B01029",
                last_updated=date(2025, 1, 15),
                version="1.0.0",
            ),
        ]
        meta = UniverseMetadata(
            name="Test Universe",
            type=UniverseType.CUSTOM,
            version="1.0.0",
            snapshot_date=date(2025, 1, 1),
            symbol_count=2,
            source="Test",
            description="Test universe",
        )
        universe = Universe(metadata=meta, symbols=symbols)

        # Save
        loader = UniverseLoader()
        loader.save(universe, csv_path)

        # Load back - metadata is reconstructed from .meta.yaml
        loaded = loader.load(csv_path)

        # Verify symbols and data preserved
        assert loaded.to_nse_symbols() == ["RELIANCE", "TCS"]
        assert loaded.get_symbol("RELIANCE").isin == "INE002A01018"
        assert loaded.get_symbol("RELIANCE").yf_symbol == "RELIANCE.NS"
        # Metadata is loaded from the saved .meta.yaml file
        assert loaded.metadata.name == "Test Universe"
        assert loaded.metadata.type == UniverseType.CUSTOM
        assert loaded.metadata.version == "1.0.0"
        assert loaded.metadata.symbol_count == 2
        assert loaded.metadata.source == "Test"
        assert loaded.metadata.description == "Test universe"


class TestValidateUniverseCSV:
    """Tests for validate_universe_csv function."""

    def test_valid_csv(self, tmp_path):
        """Test validation of valid CSV."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame(
            {
                "symbol": ["RELIANCE", "TCS"],
                "yf_symbol": ["RELIANCE.NS", "TCS.NS"],
                "isin": ["INE002A01018", "INE467B01029"],
                "last_updated": ["2025-01-01", "2025-01-01"],
                "version": ["1.0.0", "1.0.0"],
            }
        )
        df.to_csv(csv_path, index=False)

        errors = validate_universe_csv(csv_path)
        assert errors == []

    def test_missing_symbol_column(self, tmp_path):
        """Test validation catches missing symbol column."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame({"name": ["RELIANCE"]})
        df.to_csv(csv_path, index=False)

        errors = validate_universe_csv(csv_path)
        assert any("symbol" in e.lower() for e in errors)

    def test_duplicate_symbols(self, tmp_path):
        """Test validation catches duplicate symbols."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame({"symbol": ["RELIANCE", "RELIANCE"]})
        df.to_csv(csv_path, index=False)

        errors = validate_universe_csv(csv_path)
        assert any("duplicate" in e.lower() for e in errors)

    def test_invalid_isin(self, tmp_path):
        """Test validation catches invalid ISIN."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame({"symbol": ["RELIANCE"], "isin": ["INVALID"]})
        df.to_csv(csv_path, index=False)

        errors = validate_universe_csv(csv_path)
        assert any("isin" in e.lower() for e in errors)

    def test_invalid_version(self, tmp_path):
        """Test validation catches invalid version."""
        csv_path = tmp_path / "test.csv"
        df = pd.DataFrame({"symbol": ["RELIANCE"], "version": ["1.0"]})
        df.to_csv(csv_path, index=False)

        errors = validate_universe_csv(csv_path)
        assert any("version" in e.lower() for e in errors)


class TestLoadUniverseConvenience:
    """Tests for load_universe convenience function."""

    def test_load_default(self):
        """Test loading default universe."""
        # This uses the actual config/nifty100.csv
        universe = load_universe()
        assert universe.metadata.type == UniverseType.NIFTY100
        assert universe.metadata.symbol_count > 0
        assert len(universe.symbols) == universe.metadata.symbol_count


class TestCreateDefaultNifty100:
    """Tests for create_default_nifty100_csv function."""

    def test_create_default(self, tmp_path):
        """Test creating default NIFTY 100 CSV."""
        csv_path = tmp_path / "nifty100.csv"
        create_default_nifty100_csv(csv_path)

        assert csv_path.exists()
        df = pd.read_csv(csv_path)
        assert "symbol" in df.columns
        assert "yf_symbol" in df.columns
        assert "isin" in df.columns
        assert "last_updated" in df.columns
        assert "version" in df.columns
        assert len(df) > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
