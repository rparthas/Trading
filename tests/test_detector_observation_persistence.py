"""Temporary SQLite coverage for detector observation persistence."""

from datetime import date, datetime, timezone

from patterns.schema import PatternSchema, Provenance
from data.db import Database, DetectorObservationRepository


def _record() -> PatternSchema:
    return PatternSchema(
        observation={"pattern": "hammer", "direction": "LONG", "strength": 0.7,
                     "candle_index": 4, "entry_reference": 10, "stop_reference": 9,
                     "source_bar_keys": ("2026-12-30",), "source_bar_range": (4, 4)},
        provenance={"source": "detector", "detector_version": "d1",
                    "config_version": "c1", "data_revision": "r1",
                    "observed_at": datetime(2026, 12, 30, tzinfo=timezone.utc),
                    "available_at": datetime(2026, 12, 31, tzinfo=timezone.utc)},
    )


def _link_run_scan(db: Database, run_id: str, scan_id: str) -> None:
    with db.transaction() as conn:
        conn.execute(
            """INSERT INTO trading_runs
            (id, run_date, run_type, strategy_version, start_time, status)
            VALUES (?, ?, 'scan', 'v1', '2026-12-31T10:00:00', 'completed')""",
            (run_id, date(2026, 12, 31).isoformat()),
        )
        conn.execute(
            """INSERT INTO scan_results
            (id, run_id, symbol, scan_date, decision)
            VALUES (?, ?, 'TEST', '2026-12-31', 'NO_TRADE')""",
            (scan_id, run_id),
        )


def test_detector_observations_roundtrip_and_order_deterministically(tmp_path):
    db = Database(tmp_path / "observations.sqlite")
    db.init_schema()
    _link_run_scan(db, "run-1", "scan-1")
    repo = DetectorObservationRepository(db)
    record = _record()

    record_id = repo.save(record, run_id="run-1", scan_id="scan-1")
    assert record_id.startswith("detector_")
    assert repo.get(record_id) == record
    assert repo.list(run_id="run-1", scan_id="scan-1") == [record]

    with db.transaction() as conn:
        row = conn.execute("SELECT * FROM detector_observations WHERE id = ?", (record_id,)).fetchone()
    assert row["detector_version"] == "d1"
    assert row["config_version"] == "c1"
    assert row["data_revision"] == "r1"
    assert row["observation_id"] == record.observation.id
    assert row["available_at"] == "2026-12-31T00:00:00+00:00"
    assert '"keys":["2026-12-30"]' in row["source_bar_refs"]
    db.close()


def test_retry_is_idempotent_and_preserves_original_record(tmp_path):
    db = Database(tmp_path / "observations.sqlite")
    db.init_schema()
    _link_run_scan(db, "run-1", "scan-1")
    _link_run_scan(db, "run-2", "scan-2")
    repo = DetectorObservationRepository(db)
    original = _record()
    original_id = repo.save(original, run_id="run-1", scan_id="scan-1")
    assert repo.save(original, run_id="run-1", scan_id="scan-1") == original_id
    assert len(repo.list(run_id="run-1", scan_id="scan-1")) == 1
    changed_provenance = Provenance.model_validate(
        {**original.provenance.model_dump(exclude={"id"}), "data_revision": "r2"}
    )
    changed = PatternSchema(
        observation=original.observation,
        features=original.features,
        evidence=original.evidence,
        provenance=changed_provenance,
    )

    changed_id = repo.save(changed, run_id="run-2", scan_id="scan-2")

    assert original_id != changed_id
    assert repo.get(original_id) == original
    assert repo.get(changed_id) == changed
    assert repo.list(run_id="run-1") == [original]
    assert repo.list(run_id="run-2") == [changed]
    db.close()


def test_schema_migration_is_repeatable(tmp_path):
    db = Database(tmp_path / "observations.sqlite")
    db.init_schema()
    db.init_schema()
    with db.transaction() as conn:
        versions = [row[0] for row in conn.execute("SELECT version FROM schema_migrations ORDER BY version")]
    assert versions[-1] == 5
    assert versions.count(5) == 1
    db.close()
