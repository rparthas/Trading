"""Configuration package for the trading platform."""

from config.models import (
    ExecutionConfig,
    MarketDataConfig,
    PortfolioConfig,
    ResearchConfig,
    RiskConfig,
    Settings,
    ShortSellingConfig,
    StrategyConfig,
    TimeframeConfig,
    UniverseConfig,
)
from config.settings import get_settings, load_settings, reload_settings

__all__ = [
    # Models
    "MarketDataConfig",
    "UniverseConfig",
    "TimeframeConfig",
    "StrategyConfig",
    "RiskConfig",
    "PortfolioConfig",
    "ExecutionConfig",
    "ShortSellingConfig",
    "ResearchConfig",
    "Settings",
    # Functions
    "load_settings",
    "get_settings",
    "reload_settings",
]

# Backward compatibility
from config import loader as _legacy_loader

load_strategy = _legacy_loader.load_strategy

# Use new universe loader but return simple list of symbols for backward compatibility
from data.universe import load_universe as _load_universe_data

def load_universe(path=None):
    """Load trading universe and return list of symbols (backward compatible)."""
    universe = _load_universe_data(path)
    return universe.to_nse_symbols()

STRATEGY_PATH = _legacy_loader.STRATEGY_PATH
NIFTY50_PATH = _legacy_loader.NIFTY50_PATH
CONFIG_DIR = _legacy_loader.CONFIG_DIR
PROJECT_ROOT = _legacy_loader.PROJECT_ROOT