from data.cache import OHLCVCache
from data.normalizer import normalize_ohlcv
from data.universe import (
    Universe,
    UniverseConfig,
    UniverseLoader,
    UniverseMetadata,
    UniverseValidationError,
    load_universe,
    validate_universe_csv,
)
from data.models import (
    DataProvider,
    SymbolMetadata,
    UniverseType,
)

# Lazy imports for modules with heavy dependencies
def __getattr__(name: str):
    if name in {"CachedDataLoader", "get_loader", "load_ohlcv"}:
        from data.loader import CachedDataLoader, get_loader, load_ohlcv
        return {"CachedDataLoader": CachedDataLoader, "get_loader": get_loader, "load_ohlcv": load_ohlcv}[name]
    raise AttributeError(f"module 'data' has no attribute '{name}'")

__all__ = [
    "OHLCVCache",
    "normalize_ohlcv",
    "Universe",
    "UniverseConfig",
    "UniverseLoader",
    "UniverseMetadata",
    "UniverseValidationError",
    "load_universe",
    "validate_universe_csv",
    "DataProvider",
    "SymbolMetadata",
    "UniverseType",
]
# Lazy: "CachedDataLoader", "get_loader", "load_ohlcv"