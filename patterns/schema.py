"""Typed, deterministic pattern observation records.

These records are a persistence and interchange boundary. Existing detectors
continue to return ``PatternResult``; use :func:`from_pattern_result` when a
typed record is needed.
"""

from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime
from enum import Enum
from typing import Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from models.trade import Direction, PatternResult


class PatternStatus(str, Enum):
    OBSERVED = "observed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    INDETERMINATE = "indeterminate"


class Availability(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    NOT_APPLICABLE = "not_applicable"


class EvidenceStatus(str, Enum):
    CONFIRMED = "confirmed"
    AMBIGUOUS = "ambiguous"
    INSUFFICIENT = "insufficient"
    INVALID = "invalid"


class ReasonCode(str, Enum):
    MISSING = "missing"
    INVALID = "invalid"
    INSUFFICIENT_DATA = "insufficient_data"
    NOT_COMPUTED = "not_computed"
    NOT_APPLICABLE = "not_applicable"
    OTHER = "other"


def _canonical(value: Any) -> str:
    """Return stable JSON for values accepted by the schema models."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class StableRecord(BaseModel):
    """Base for immutable records whose IDs are content addressed."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    id: str = ""
    _id_prefix: ClassVar[str] = "record"

    @model_validator(mode="after")
    def _assign_and_check_id(self):
        expected = self.stable_id()
        if self.id and self.id != expected:
            raise ValueError(f"id does not match record content; expected {expected}")
        if not self.id:
            object.__setattr__(self, "id", expected)
        return self

    def stable_id(self) -> str:
        payload = self.model_dump(mode="json", exclude={"id"})
        digest = hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()[:24]
        return f"{self._id_prefix}_{digest}"


class Reason(StableRecord):
    _id_prefix: ClassVar[str] = "reason"
    code: ReasonCode
    message: str = ""
    field: str | None = None


class Feature(StableRecord):
    _id_prefix: ClassVar[str] = "feature"
    name: str = Field(min_length=1)
    value: float | int | str | bool | None
    unit: str | None = None
    availability: Availability = Availability.AVAILABLE
    reason: Reason | None = None

    @model_validator(mode="after")
    def _availability_has_reason(self):
        if self.value is None and self.availability == Availability.AVAILABLE:
            raise ValueError("null feature values require an unavailable reason")
        if self.value is not None and self.availability != Availability.AVAILABLE:
            raise ValueError("unavailable feature values must be null")
        if isinstance(self.value, float) and not math.isfinite(self.value):
            raise ValueError("feature values must be finite")
        if self.availability == Availability.AVAILABLE and self.reason is not None:
            raise ValueError("available features cannot have an unavailable reason")
        if self.availability != Availability.AVAILABLE and self.reason is None:
            raise ValueError("unavailable features require a reason")
        return self


class Evidence(StableRecord):
    _id_prefix: ClassVar[str] = "evidence"
    feature_id: str = Field(min_length=1)
    source: str = Field(min_length=1)
    detail: str = ""
    status: EvidenceStatus = EvidenceStatus.CONFIRMED
    availability: Availability = Availability.AVAILABLE
    reason: Reason | None = None

    @model_validator(mode="after")
    def _availability_has_reason(self):
        if self.availability == Availability.AVAILABLE and self.reason is not None:
            raise ValueError("available evidence cannot have an unavailable reason")
        if self.availability != Availability.AVAILABLE and self.reason is None:
            raise ValueError("unavailable evidence requires a reason")
        return self


class Observation(StableRecord):
    _id_prefix: ClassVar[str] = "observation"
    pattern: str = Field(min_length=1)
    direction: Direction
    strength: float = Field(ge=0.0, le=1.0)
    candle_index: int = Field(ge=0)
    legacy_candle_index: int | None = None
    entry_reference: float
    stop_reference: float
    feature_ids: tuple[str, ...] = ()
    evidence_ids: tuple[str, ...] = ()
    source_bar_keys: tuple[str, ...] = ()
    source_bar_range: tuple[int, int] | None = None
    status: PatternStatus = PatternStatus.OBSERVED
    reasons: tuple[Reason, ...] = ()

    @field_validator("strength", "entry_reference", "stop_reference")
    @classmethod
    def _numeric_values_are_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("observation numeric values must be finite")
        return value

    @model_validator(mode="after")
    def _validate_source_range_and_reasons(self):
        if self.source_bar_range is not None:
            start, end = self.source_bar_range
            if start < 0 or end < start:
                raise ValueError("source_bar_range must be non-negative and ordered")
        if self.status in {PatternStatus.REJECTED, PatternStatus.INDETERMINATE} and not self.reasons:
            raise ValueError("rejected or indeterminate observations require reasons")
        if self.status in {PatternStatus.OBSERVED, PatternStatus.ACCEPTED} and self.reasons:
            raise ValueError("observed or accepted observations cannot have failure reasons")
        return self


class Provenance(StableRecord):
    _id_prefix: ClassVar[str] = "provenance"
    source: str = Field(min_length=1)
    detector_version: str | None = None
    config_version: str | None = None
    data_revision: str | None = None
    strategy_version: str | None = None
    data_timestamp: datetime | None = None
    observed_at: datetime | None = None
    available_at: datetime | None = None
    attributes: dict[str, str] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _availability_is_not_backdated(self):
        if self.observed_at is not None and self.available_at is not None and self.available_at < self.observed_at:
            raise ValueError("available_at cannot precede observed_at")
        return self


class PatternSchema(BaseModel):
    """Complete typed record for a pattern observation."""

    model_config = ConfigDict(extra="forbid", frozen=True)
    schema_version: int = Field(default=1, ge=1)
    observation: Observation
    features: tuple[Feature, ...] = ()
    evidence: tuple[Evidence, ...] = ()
    provenance: Provenance

    @model_validator(mode="after")
    def _references_resolve(self):
        feature_ids = {feature.id for feature in self.features}
        evidence_ids = {item.id for item in self.evidence}
        if len(feature_ids) != len(self.features) or len(evidence_ids) != len(self.evidence):
            raise ValueError("feature and evidence IDs must be unique")
        if not set(self.observation.feature_ids).issubset(feature_ids):
            raise ValueError("observation references an unknown feature")
        if not set(self.observation.evidence_ids).issubset(evidence_ids):
            raise ValueError("observation references unknown evidence")
        if any(item.feature_id not in feature_ids for item in self.evidence):
            raise ValueError("evidence references an unknown feature")
        return self

    def to_json(self) -> str:
        """Serialize with stable key ordering and compact separators."""
        return _canonical(self.model_dump(mode="json"))

    @classmethod
    def from_json(cls, value: str) -> "PatternSchema":
        return cls.model_validate_json(value)

    def to_pattern_result(self) -> PatternResult:
        """Convert the observation back to the legacy detector result."""
        validation = {feature.name: float(feature.value) for feature in self.features
                      if isinstance(feature.value, (int, float)) and feature.availability == Availability.AVAILABLE}
        return PatternResult(
            pattern=self.observation.pattern,
            direction=self.observation.direction,
            strength=self.observation.strength,
            candle_index=(self.observation.legacy_candle_index
                          if self.observation.legacy_candle_index is not None
                          else self.observation.candle_index),
            entry_reference=self.observation.entry_reference,
            stop_reference=self.observation.stop_reference,
            validation=validation,
        )


def from_pattern_result(
    result: PatternResult,
    *,
    source: str = "pattern_detector",
    strategy_version: str | None = None,
    data_timestamp: datetime | None = None,
    observed_at: datetime | None = None,
    available_at: datetime | None = None,
    detector_version: str | None = "legacy-v1",
    config_version: str | None = None,
    data_revision: str | None = None,
    source_bar_keys: tuple[str, ...] = (),
    source_bar_range: tuple[int, int] | None = None,
    candle_index: int | None = None,
) -> PatternSchema:
    """Explicitly adapt the legacy ``PatternResult`` into typed schema data."""
    features = tuple(Feature(name=name, value=value) for name, value in sorted(result.validation.items()))
    evidence = tuple(Evidence(feature_id=feature.id, source=source, detail=f"{feature.name}={feature.value}")
                     for feature in features)
    observation = Observation(
        pattern=result.pattern,
        direction=result.direction,
        strength=result.strength,
        candle_index=max(result.candle_index, 0) if candle_index is None else candle_index,
        legacy_candle_index=result.candle_index,
        entry_reference=result.entry_reference,
        stop_reference=result.stop_reference,
        feature_ids=tuple(feature.id for feature in features),
        evidence_ids=tuple(item.id for item in evidence),
        source_bar_keys=source_bar_keys,
        source_bar_range=source_bar_range,
    )
    return PatternSchema(
        observation=observation,
        features=features,
        evidence=evidence,
        provenance=Provenance(source=source, strategy_version=strategy_version,
                              data_timestamp=data_timestamp, observed_at=observed_at,
                              available_at=available_at or observed_at,
                              detector_version=detector_version, config_version=config_version,
                              data_revision=data_revision),
    )


def serialize_pattern_schema(value: PatternSchema) -> str:
    """Stable serialization helper for callers that prefer functions."""
    return value.to_json()


def deserialize_pattern_schema(value: str) -> PatternSchema:
    """Parse and validate a serialized schema record."""
    return PatternSchema.from_json(value)
