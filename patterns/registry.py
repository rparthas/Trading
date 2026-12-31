"""Versioned detector registry; structure families remain experimental."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DetectorRegistration:
    name: str
    version: str
    experimental: bool
    enabled_for_qualification: bool


DETECTOR_REGISTRY = {
    "baseline_candles": DetectorRegistration("baseline_candles", "legacy-v1", False, True),
    "market_structure": DetectorRegistration("market_structure", "structure-2x2-v1", True, False),
    "bos_zones_pullbacks": DetectorRegistration("bos_zones_pullbacks", "lifecycles-v1", True, False),
}


def qualification_enabled(name: str) -> bool:
    registration = DETECTOR_REGISTRY.get(name)
    return bool(registration and registration.enabled_for_qualification)
