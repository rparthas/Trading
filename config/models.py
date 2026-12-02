"""Configuration models for the trading platform."""

from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class MarketDataConfig(BaseModel):
    """Market data configuration."""

    provider: Literal["yfinance", "nse", "manual"] = "yfinance"
    symbol_suffix: str = ".NS"
    cache_dir: Path = Field(default_factory=lambda: Path("data/cache"))

    model_config = ConfigDict(validate_assignment=True)


class UniverseConfig(BaseModel):
    """Universe/symbol configuration."""

    type: Literal["nifty50", "nifty100", "custom"] = "nifty100"
    symbols_source: Path = Field(default_factory=lambda: Path("config/nifty100.csv"))

    model_config = ConfigDict(validate_assignment=True)


class TimeframeConfig(BaseModel):
    """Timeframe configuration."""

    primary: Literal["1d", "1wk", "1mo"] = "1d"
    lookback_months: int = Field(default=12, ge=1, le=60)
    sr_lookback_months: int = Field(default=24, ge=1, le=120)
    holding_period_days: tuple[int, int] = Field(default=(3, 10))

    @field_validator("holding_period_days", mode="before")
    @classmethod
    def _validate_holding_period(cls, v):
        if isinstance(v, list):
            v = tuple(v)
        if len(v) != 2 or v[0] >= v[1]:
            raise ValueError("holding_period_days must be (min, max) with min < max")
        return v

    model_config = ConfigDict(validate_assignment=True)


class StrategyConfig(BaseModel):
    """Strategy configuration."""

    version: str = "1.0.0"
    timeframe: TimeframeConfig = Field(default_factory=TimeframeConfig)

    model_config = ConfigDict(validate_assignment=True)


class RiskConfig(BaseModel):
    """Risk management configuration."""

    max_risk_per_trade_pct: float = Field(default=0.5, gt=0, le=10)
    max_position_pct: float = Field(default=10.0, gt=0, le=100)
    max_open_positions: int = Field(default=5, ge=1, le=50)
    max_gross_exposure_pct: float = Field(default=100.0, gt=0, le=300)
    indicator_confirmation_size_multiplier: float = Field(default=1.25, ge=1.0, le=3.0)

    model_config = ConfigDict(validate_assignment=True)


class PortfolioConfig(BaseModel):
    """Portfolio configuration."""

    name: str = "primary-paper"
    initial_capital: float = Field(default=500000.0, gt=0)
    currency: str = "INR"
    universe: UniverseConfig = Field(default_factory=UniverseConfig)
    strategy: StrategyConfig = Field(default_factory=StrategyConfig)
    risk: RiskConfig = Field(default_factory=RiskConfig)

    model_config = ConfigDict(validate_assignment=True)


class ExecutionConfig(BaseModel):
    """Paper execution configuration."""

    mode: Literal["paper", "backtest"] = "paper"
    fill_policy: Literal["next_session_open", "next_session_close", "vwap"] = "next_session_open"
    slippage_bps: int = Field(default=10, ge=0, le=1000)
    brokerage_enabled: bool = True

    model_config = ConfigDict(validate_assignment=True)


class ShortSellingConfig(BaseModel):
    """Short selling configuration."""

    enabled: bool = True
    synthetic: bool = True
    max_short_exposure_pct: float = Field(default=50.0, ge=0, le=100)
    borrow_cost_annual_pct: float = Field(default=0.0, ge=0, le=20)

    model_config = ConfigDict(validate_assignment=True)


class RegimeConfig(BaseModel):
    """Market regime classification configuration."""

    bullish_rsi_threshold: float = Field(default=55.0, ge=0, le=100)
    bearish_rsi_threshold: float = Field(default=45.0, ge=0, le=100)
    adx_trend_threshold: float = Field(default=25.0, ge=0, le=100)
    adx_sideways_threshold: float = Field(default=25.0, ge=0, le=100)
    high_volatility_atr_pct: float = Field(default=2.0, gt=0, le=50)
    low_volatility_atr_pct: float = Field(default=0.5, gt=0, le=50)

    model_config = ConfigDict(validate_assignment=True)


class ResearchConfig(BaseModel):
    """Research and experimental configuration."""

    isolated_portfolios: bool = True
    auto_promote_experiments: bool = False
    regime: RegimeConfig = Field(default_factory=RegimeConfig)

    model_config = ConfigDict(validate_assignment=True)


class Settings(BaseModel):
    """Main application settings."""

    market_data: MarketDataConfig = Field(default_factory=MarketDataConfig)
    portfolio: PortfolioConfig = Field(default_factory=PortfolioConfig)
    execution: ExecutionConfig = Field(default_factory=ExecutionConfig)
    short_selling: ShortSellingConfig = Field(default_factory=ShortSellingConfig)
    research: ResearchConfig = Field(default_factory=ResearchConfig)
    regime: RegimeConfig = Field(default_factory=RegimeConfig)

    model_config = ConfigDict(validate_assignment=True, extra="forbid")

    @model_validator(mode="after")
    def validate_cross_fields(self):
        """Cross-field validation."""
        if self.execution.mode == "paper" and not self.portfolio.name:
            raise ValueError("portfolio name required for paper trading")
        return self