"""Settings loader with YAML and environment variable support."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from config.models import Settings


class SettingsLoader:
    """Load and validate settings from multiple sources."""

    DEFAULT_CONFIG_PATHS = [
        Path("config/settings.yaml"),
        Path("config/settings.local.yaml"),
        Path("config/production.yaml"),
    ]

    def __init__(self, config_paths: list[Path] | None = None):
        self.config_paths = config_paths or self.DEFAULT_CONFIG_PATHS

    def load(self) -> Settings:
        """Load settings from all sources with precedence."""
        merged = {}

        # 1. Load from YAML files (later files override earlier)
        for path in self.config_paths:
            if path.exists():
                with path.open() as f:
                    data = yaml.safe_load(f) or {}
                merged = self._deep_merge(merged, data)

        # 2. Override with environment variables
        env_overrides = self._load_env_overrides()
        merged = self._deep_merge(merged, env_overrides)

        # 3. Validate and return
        try:
            return Settings(**merged)
        except ValidationError as e:
            raise ValueError(f"Configuration validation failed: {e}") from e

    def _load_env_overrides(self) -> dict[str, Any]:
        """Load configuration from environment variables."""
        overrides = {}
        prefix = "TRADING_"

        # Map environment variables to config paths
        env_mapping = {
            "TRADING_INITIAL_CAPITAL": ("portfolio", "initial_capital", float),
            "TRADING_CURRENCY": ("portfolio", "currency", str),
            "TRADING_UNIVERSE_TYPE": ("portfolio", "universe", "type", str),
            "TRADING_SYMBOLS_SOURCE": ("portfolio", "universe", "symbols_source", str),
            "TRADING_MAX_RISK_PCT": ("portfolio", "risk", "max_risk_per_trade_pct", float),
            "TRADING_MAX_POSITION_PCT": ("portfolio", "risk", "max_position_pct", float),
            "TRADING_MAX_OPEN_POSITIONS": ("portfolio", "risk", "max_open_positions", int),
            "TRADING_MAX_GROSS_EXPOSURE_PCT": ("portfolio", "risk", "max_gross_exposure_pct", float),
            "TRADING_EXECUTION_MODE": ("execution", "mode", str),
            "TRADING_FILL_POLICY": ("execution", "fill_policy", str),
            "TRADING_SLIPPAGE_BPS": ("execution", "slippage_bps", int),
            "TRADING_BROKERAGE_ENABLED": ("execution", "brokerage_enabled", lambda x: x.lower() == "true"),
            "TRADING_SHORT_ENABLED": ("short_selling", "enabled", lambda x: x.lower() == "true"),
            "TRADING_MAX_SHORT_EXPOSURE": ("short_selling", "max_short_exposure_pct", float),
            "TRADING_BORROW_COST": ("short_selling", "borrow_cost_annual_pct", float),
            "TRADING_RESEARCH_ISOLATED": ("research", "isolated_portfolios", lambda x: x.lower() == "true"),
            "TRADING_AUTO_PROMOTE": ("research", "auto_promote_experiments", lambda x: x.lower() == "true"),
            "TRADING_DATA_PROVIDER": ("market_data", "provider", str),
            "TRADING_CACHE_DIR": ("market_data", "cache_dir", Path),
        }

        for env_var, path in env_mapping.items():
            value = os.getenv(env_var)
            if value is not None:
                converter = path[-1] if isinstance(path[-1], type) or callable(path[-1]) else str
                keys = path[:-1] if isinstance(path[-1], type) or callable(path[-1]) else path
                self._set_nested(overrides, keys, converter(value))

        return overrides

    @staticmethod
    def _set_nested(d: dict, keys: tuple, value: Any) -> None:
        """Set nested dictionary value."""
        for key in keys[:-1]:
            d = d.setdefault(key, {})
        d[keys[-1]] = value

    @staticmethod
    def _deep_merge(base: dict, override: dict) -> dict:
        """Deep merge two dictionaries."""
        result = base.copy()
        for key, value in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(value, dict):
                result[key] = SettingsLoader._deep_merge(result[key], value)
            else:
                result[key] = value
        return result


def load_settings(config_paths: list[Path] | None = None) -> Settings:
    """Convenience function to load settings."""
    loader = SettingsLoader(config_paths)
    return loader.load()


# Global settings instance (lazy-loaded)
_settings: Settings | None = None


def get_settings() -> Settings:
    """Get global settings instance (singleton)."""
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def reload_settings(config_paths: list[Path] | None = None) -> Settings:
    """Reload settings from sources."""
    global _settings
    _settings = load_settings(config_paths)
    return _settings