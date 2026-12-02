"""Legacy configuration loader for backward compatibility."""

from pathlib import Path

import yaml

CONFIG_DIR = Path(__file__).parent
STRATEGY_PATH = CONFIG_DIR / "strategy.yaml"
NIFTY50_PATH = CONFIG_DIR / "nifty50.csv"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_strategy(path: Path | None = None) -> dict:
    """Load strategy configuration from YAML (legacy)."""
    with open(path or STRATEGY_PATH) as f:
        return yaml.safe_load(f)


def load_universe(path: Path | None = None) -> list[str]:
    """Load trading universe from CSV (legacy)."""
    import pandas as pd

    if path is None:
        cfg = load_strategy()
        symbols_source = cfg.get("universe", {}).get("symbols_source", "nifty50.csv")
        # Handle both relative paths (with/without config/ prefix)
        if not Path(symbols_source).is_absolute():
            if symbols_source.startswith("config/"):
                path = PROJECT_ROOT / symbols_source
            else:
                path = CONFIG_DIR / symbols_source
        else:
            path = Path(symbols_source)
    df = pd.read_csv(path)
    return df["symbol"].tolist()