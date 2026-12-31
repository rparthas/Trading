"""Validation, stable IDs, and legacy adapter coverage for pattern schema."""

import json

import pytest
from pydantic import ValidationError

from models.trade import Direction, PatternResult
from patterns.schema import (
    Availability,
    Evidence,
    EvidenceStatus,
    Feature,
    PatternSchema,
    PatternStatus,
    Provenance,
    Reason,
    ReasonCode,
    deserialize_pattern_schema,
    from_pattern_result,
)


def _legacy_result() -> PatternResult:
    return PatternResult(
        pattern="bullish_engulfing",
        direction=Direction.LONG,
        strength=0.82,
        candle_index=23,
        entry_reference=101.5,
        stop_reference=98.0,
        validation={"body_ratio": 0.71, "volume_ratio": 1.4},
    )


def test_legacy_adapter_roundtrips_pattern_result():
    result = _legacy_result()
    schema = from_pattern_result(result, source="unit_test", strategy_version="2.1")

    assert schema.observation.status is PatternStatus.OBSERVED
    assert schema.provenance.source == "unit_test"
    assert schema.to_pattern_result() == result


def test_schema_serialization_is_deterministic_and_roundtrips():
    schema = from_pattern_result(_legacy_result())

    serialized = schema.to_json()
    assert serialized == schema.to_json()
    assert deserialize_pattern_schema(serialized) == schema
    assert json.dumps(json.loads(serialized), sort_keys=True, separators=(",", ":")) == serialized


def test_record_ids_are_stable_and_content_addressed():
    first = Feature(name="volume_ratio", value=1.4)
    second = Feature(name="volume_ratio", value=1.4)
    changed = Feature(name="volume_ratio", value=1.5)

    assert first.id == second.id
    assert first.id != changed.id
    assert Feature.model_validate(first.model_dump()) == first
    with pytest.raises(ValidationError, match="id does not match"):
        Feature(id="feature_wrong", name="volume_ratio", value=1.4)


def test_unavailable_feature_and_evidence_require_reason():
    with pytest.raises(ValidationError, match="require a reason"):
        Feature(name="volume_ratio", value=None, availability=Availability.UNAVAILABLE)

    reason = Reason(code=ReasonCode.MISSING, message="volume series missing", field="volume")
    feature = Feature(name="volume_ratio", value=None, availability=Availability.UNAVAILABLE, reason=reason)
    evidence = Evidence(feature_id=feature.id, source="volume_check", availability=Availability.UNAVAILABLE, reason=reason)
    schema = PatternSchema(
        observation={"pattern": "hammer", "direction": Direction.LONG, "strength": 0.7,
                     "candle_index": 4, "entry_reference": 10, "stop_reference": 9,
                     "feature_ids": [feature.id], "evidence_ids": [evidence.id]},
        features=(feature,), evidence=(evidence,), provenance=Provenance(source="detector"),
    )
    assert schema.features[0].reason == reason


def test_null_and_nonfinite_feature_values_are_never_available_values():
    with pytest.raises(ValidationError, match="null feature values"):
        Feature(name="ratio", value=None)
    with pytest.raises(ValidationError, match="finite"):
        Feature(name="ratio", value=float("nan"))
    with pytest.raises(ValidationError, match="finite"):
        Feature(name="ratio", value=float("inf"))


def test_provenance_cannot_backdate_availability():
    with pytest.raises(ValidationError, match="cannot precede"):
        Provenance(source="detector", observed_at="2026-12-31T00:00:00Z",
                   available_at="2026-12-30T23:59:59Z")


def test_provenance_and_source_bar_contract_roundtrip():
    schema = PatternSchema(
        observation={"pattern": "hammer", "direction": Direction.LONG, "strength": 0.7,
                     "candle_index": 4, "entry_reference": 10, "stop_reference": 9,
                     "source_bar_keys": ("2026-12-30",), "source_bar_range": (4, 4)},
        evidence=(),
        provenance={"source": "detector", "observed_at": "2026-12-31T10:00:00Z",
                    "available_at": "2026-12-31T10:00:02Z", "detector_version": "3",
                    "config_version": "cfg-7", "data_revision": "rev-12"},
    )
    restored = PatternSchema.from_json(schema.to_json())
    assert restored.provenance.observed_at < restored.provenance.available_at
    assert restored.provenance.detector_version == "3"
    assert restored.provenance.config_version == "cfg-7"
    assert restored.provenance.data_revision == "rev-12"
    assert restored.observation.source_bar_keys == ("2026-12-30",)


def test_evidence_status_and_observation_failure_reasons_are_typed():
    feature = Feature(name="trend", value="up")
    evidence = Evidence(feature_id=feature.id, source="trend_detector", status=EvidenceStatus.AMBIGUOUS)
    reason = Reason(code=ReasonCode.INSUFFICIENT_DATA, message="too few bars")
    observation = {
        "pattern": "hammer", "direction": Direction.LONG, "strength": 0.4,
        "candle_index": 4, "entry_reference": 10, "stop_reference": 9,
        "feature_ids": (feature.id,), "evidence_ids": (evidence.id,),
        "status": PatternStatus.INDETERMINATE, "reasons": (reason,),
    }
    schema = PatternSchema(observation=observation, features=(feature,), evidence=(evidence,),
                           provenance={"source": "detector"})
    assert schema.evidence[0].status is EvidenceStatus.AMBIGUOUS
    assert schema.observation.reasons == (reason,)
    with pytest.raises(ValidationError, match="require reasons"):
        PatternSchema(observation={**observation, "reasons": ()}, features=(feature,), evidence=(evidence,),
                      provenance={"source": "detector"})


def test_schema_rejects_unresolved_references_and_invalid_strength():
    with pytest.raises(ValidationError, match="unknown feature"):
        PatternSchema(
            observation={"pattern": "hammer", "direction": Direction.LONG, "strength": 0.7,
                         "candle_index": 4, "entry_reference": 10, "stop_reference": 9,
                         "feature_ids": ["feature_missing"]},
            provenance={"source": "detector"},
        )
    with pytest.raises(ValidationError, match="finite"):
        PatternSchema(
            observation={"pattern": "hammer", "direction": Direction.LONG, "strength": 0.7,
                         "candle_index": 4, "entry_reference": float("inf"), "stop_reference": 9},
            provenance={"source": "detector"},
        )
    with pytest.raises(ValidationError):
        PatternSchema(
            observation={"pattern": "hammer", "direction": Direction.LONG, "strength": 1.1,
                         "candle_index": 4, "entry_reference": 10, "stop_reference": 9},
            provenance={"source": "detector"},
        )
