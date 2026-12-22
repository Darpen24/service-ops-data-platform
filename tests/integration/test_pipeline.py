"""Phase 3 pipeline integration tests against disposable PostgreSQL schemas."""

from __future__ import annotations

import os
from copy import deepcopy
from datetime import timedelta
from pathlib import Path

import psycopg
import pytest

from service_ops import database
from service_ops.generation.io import read_committed_sample
from service_ops.ingestion import pipeline
from service_ops.ingestion.csv_import import import_csv, load_config


@pytest.fixture()
def conn() -> psycopg.Connection[tuple[object, ...]]:
    """Provide a reset local schema only when integration configuration exists."""
    if not os.getenv("POSTGRES_HOST"):
        pytest.skip("PostgreSQL integration environment is not configured")
    connection = database.connection()
    connection.execute((database.DDL / "999_reset.sql").read_text(encoding="utf-8"))
    connection.commit()
    database.initialise(connection)
    yield connection
    connection.execute((database.DDL / "999_reset.sql").read_text(encoding="utf-8"))
    connection.commit()
    connection.close()


def test_pipeline_is_idempotent_and_tracks_watermark(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """A repeated batch has no staged duplicates and does not advance the watermark."""
    records, manifest = read_committed_sample(database.SAMPLE)
    first = pipeline.run_records(
        conn, records, "pipeline-test", manifest["reproducibility_checksum"]
    )
    second = pipeline.run_records(
        conn, records, "pipeline-test", manifest["reproducibility_checksum"]
    )
    assert first.status == "succeeded"
    assert first.inserted_count == 25
    assert second.inserted_count == 0
    assert second.watermark_after == first.watermark_after
    assert conn.execute("SELECT count(*) FROM staging.ticket_ingest").fetchone() == (25,)


def test_invalid_record_is_quarantined_and_late_record_is_updated(
    conn: psycopg.Connection[tuple[object, ...]],
) -> None:
    """Bad timestamps are quarantined while a corrected late ticket is accepted later."""
    source_records, manifest = read_committed_sample(database.SAMPLE)
    records = pipeline.normalise_pipeline_records(source_records)
    invalid = deepcopy(records)
    invalid["tickets"][0]["updated_at"] = invalid["tickets"][0]["created_at"] - timedelta(minutes=1)
    partial = pipeline.run_records(
        conn, invalid, "pipeline-invalid", manifest["reproducibility_checksum"]
    )
    assert partial.status == "partial"
    assert partial.quarantined_count == 1
    assert conn.execute("SELECT count(*) FROM audit.quarantine_records").fetchone() == (1,)

    late = deepcopy(records)
    latest_source_update = max(ticket["updated_at"] for ticket in records["tickets"])
    late["tickets"][0]["updated_at"] = latest_source_update + timedelta(days=1)
    corrected = pipeline.run_records(
        conn, late, "pipeline-late", manifest["reproducibility_checksum"]
    )
    assert corrected.watermark_after is not None
    assert corrected.inserted_count >= 1


def test_csv_import_keeps_the_latest_version_and_can_be_repeated(
    conn: psycopg.Connection[tuple[object, ...]], tmp_path: Path
) -> None:
    """A changed ticket gets a new version, and importing the same file twice adds nothing."""
    config = load_config(database.ROOT / "config" / "jira_csv.toml")
    export = database.ROOT / "data" / "sample" / "jira" / "export_example.csv"
    first = import_csv(conn, export, config)
    assert (first.status, first.inserted_count, first.quarantined_count) == ("partial", 4, 2)
    repeat = import_csv(conn, export, config)
    assert (repeat.inserted_count, repeat.updated_count) == (0, 0)

    # IT-104 changes. IT-100 is older than everything imported so far and must still arrive.
    text = export.read_text(encoding="utf-8").replace(
        "Low,New monitor,,03/Dec/26 10:00 AM,03/Dec/26 10:00 AM",
        "High,New monitor,,03/Dec/26 10:00 AM,05/Dec/26 10:00 AM",
    )
    text += "IT-100,Incident,Open,Low,Old,,01/Nov/26 9:00 AM,01/Nov/26 9:00 AM,,VPN,Network,,\n"
    changed = tmp_path / "changed.csv"
    changed.write_text(text, encoding="utf-8")
    second = import_csv(conn, changed, config)
    assert (second.inserted_count, second.updated_count) == (1, 1)
    assert conn.execute(
        "SELECT payload ->> 'priority' FROM staging.ticket_ingest WHERE ticket_id = 'IT-104' "
        "ORDER BY source_updated_at DESC LIMIT 1"
    ).fetchone() == ("P2",)
