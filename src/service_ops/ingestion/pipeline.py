"""Small, explicit Phase 3 ELT ingestion with audit, watermark, and quarantine handling."""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Sequence
from copy import deepcopy
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any, cast
from uuid import UUID, uuid4

import psycopg
from psycopg.types.json import Jsonb

from service_ops.generation.generator import Dataset

LOGGER = logging.getLogger(__name__)
SOURCE_NAME = "phase-01-parquet"
TICKET_TIMESTAMP_FIELDS = (
    "created_at",
    "updated_at",
    "first_response_at",
    "in_progress_at",
    "resolved_at",
    "closed_at",
)


# Exports do not always contain these, so only the created and updated times are required.
OPTIONAL_TIMESTAMP_FIELDS = {"first_response_at", "in_progress_at", "resolved_at", "closed_at"}


@dataclass(frozen=True)
class RejectedRecord:
    """A source row that could not be turned into a ticket."""

    identifier: str | None
    rule: str
    reason: str
    payload: dict[str, Any]


@dataclass(frozen=True)
class PipelineResult:
    """Observable outcome of one source batch."""

    run_id: UUID
    batch_id: str
    status: str
    inserted_count: int
    updated_count: int
    quarantined_count: int
    watermark_before: datetime | None
    watermark_after: datetime | None

    def as_dict(self) -> dict[str, object]:
        """Return JSON-safe structured command output."""
        return asdict(self)


def _checksum(record: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(record, sort_keys=True, separators=(",", ":"), default=_json_default).encode()
    ).hexdigest()


def _json_default(value: object) -> str:
    if isinstance(value, datetime):
        return value.astimezone(UTC).isoformat().replace("+00:00", "Z")
    return str(value)


def _json_payload(record: dict[str, Any]) -> dict[str, Any]:
    """Make timestamps and other typed Parquet values safe for JSONB audit storage."""
    return cast(dict[str, Any], json.loads(json.dumps(record, default=_json_default)))


def parse_timestamp(value: object, field_name: str, *, nullable: bool = False) -> datetime | None:
    """Return a UTC-aware timestamp from the Phase 1 ISO contract or a datetime input."""
    if value is None:
        if nullable:
            return None
        raise ValueError(f"{field_name} is required")
    if isinstance(value, datetime):
        parsed = value
    elif isinstance(value, str):
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as error:
            raise ValueError(f"{field_name} must be an ISO-8601 timestamp") from error
    else:
        raise ValueError(f"{field_name} must be a timestamp string or datetime")
    if parsed.tzinfo is None:
        raise ValueError(f"{field_name} must include a timezone")
    return parsed.astimezone(UTC)


def normalise_pipeline_records(records: Dataset) -> Dataset:
    """Return a copied pipeline input with all lifecycle timestamps as UTC datetimes."""
    normalised = deepcopy(records)
    for ticket in normalised["tickets"]:
        for field_name in TICKET_TIMESTAMP_FIELDS:
            ticket[field_name] = parse_timestamp(
                ticket.get(field_name),
                field_name,
                nullable=field_name in {"resolved_at", "closed_at"},
            )
    for event in normalised["ticket_status_history"]:
        event["changed_at"] = parse_timestamp(event.get("changed_at"), "changed_at")
    return normalised


def _normalise_ticket(ticket: dict[str, Any]) -> dict[str, Any]:
    """Normalise one ticket so bad source values can be quarantined independently."""
    normalised = deepcopy(ticket)
    for field_name in TICKET_TIMESTAMP_FIELDS:
        normalised[field_name] = parse_timestamp(
            normalised.get(field_name),
            field_name,
            nullable=field_name in OPTIONAL_TIMESTAMP_FIELDS,
        )
    return normalised


def _ticket_error(ticket: dict[str, Any]) -> tuple[str, str] | None:
    if not ticket.get("ticket_id"):
        return "required_ticket_id", "ticket_id is required"
    created_at = ticket.get("created_at")
    updated_at = ticket.get("updated_at")
    if not isinstance(created_at, datetime) or not isinstance(updated_at, datetime):
        return "required_timestamp", "created_at and updated_at must be UTC-aware datetimes"
    if updated_at < created_at:
        return "ticket_timestamp_order", "updated_at is earlier than created_at"
    resolved_at = ticket.get("resolved_at")
    if isinstance(resolved_at, datetime) and resolved_at < created_at:
        return "ticket_timestamp_order", "resolved_at is earlier than created_at"
    return None


def _watermark(conn: psycopg.Connection[Any], source_name: str) -> datetime | None:
    row = conn.execute(
        "SELECT watermark_at FROM audit.pipeline_watermarks WHERE source_name = %s", (source_name,)
    ).fetchone()
    return None if row is None else row[0]


def _record_run_start(
    conn: psycopg.Connection[Any],
    run_id: UUID,
    source_name: str,
    batch_id: str,
    checksum: str,
    watermark: datetime | None,
) -> None:
    conn.execute(
        "INSERT INTO audit.pipeline_runs(run_id, source_name, batch_id, source_checksum, status, "
        "watermark_before) VALUES (%s, %s, %s, %s, 'running', %s)",
        (run_id, source_name, batch_id, checksum, watermark),
    )
    conn.commit()


def _quarantine(
    conn: psycopg.Connection[Any],
    run_id: UUID,
    source_name: str,
    batch_id: str,
    record: RejectedRecord,
) -> None:
    conn.execute(
        "INSERT INTO audit.quarantine_records("
        "run_id, source_name, batch_id, record_identifier, rule_name, reason, raw_payload"
        ") VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (
            run_id,
            source_name,
            batch_id,
            record.identifier,
            record.rule,
            record.reason,
            Jsonb(_json_payload(record.payload)),
        ),
    )


def run_records(
    conn: psycopg.Connection[Any],
    records: Dataset,
    batch_id: str,
    source_checksum: str,
    *,
    source_name: str = SOURCE_NAME,
    rejected: Sequence[RejectedRecord] = (),
    skip_before_watermark: bool = True,
) -> PipelineResult:
    """Stage valid tickets, quarantine invalid records, and advance the watermark atomically.

    With skip_before_watermark, records that are not newer than the last run are skipped without
    a check. File exports turn this off, because a file can hold older tickets that were never
    imported. Each ticket is then compared with its latest staged version instead.
    """
    run_id = uuid4()
    watermark_before = _watermark(conn, source_name)
    _record_run_start(conn, run_id, source_name, batch_id, source_checksum, watermark_before)
    for record in rejected:
        _quarantine(conn, run_id, source_name, batch_id, record)
    quarantined = len(rejected)
    valid_tickets: list[dict[str, Any]] = []
    for source_ticket in records["tickets"]:
        issue: tuple[str, str] | None
        try:
            ticket = _normalise_ticket(source_ticket)
            issue = _ticket_error(ticket)
        except ValueError as error:
            ticket = source_ticket
            issue = "invalid_timestamp", str(error)
        if issue is None:
            valid_tickets.append(ticket)
            continue
        rule, reason = issue
        _quarantine(
            conn,
            run_id,
            source_name,
            batch_id,
            RejectedRecord(ticket.get("ticket_id"), rule, reason, ticket),
        )
        quarantined += 1
    conn.commit()

    try:
        with conn.transaction():
            inserted = 0
            updated = 0
            watermark_after = watermark_before
            for ticket in valid_tickets:
                updated_at = ticket["updated_at"]
                record_checksum = _checksum(ticket)
                if skip_before_watermark:
                    if watermark_before is not None and updated_at <= watermark_before:
                        continue
                    existing = conn.execute(
                        "SELECT record_checksum FROM staging.ticket_ingest WHERE batch_id = %s "
                        "AND ticket_id = %s",
                        (batch_id, ticket["ticket_id"]),
                    ).fetchone()
                else:
                    existing = conn.execute(
                        "SELECT record_checksum, source_updated_at FROM staging.ticket_ingest "
                        "WHERE ticket_id = %s "
                        "ORDER BY source_updated_at DESC, ingested_at DESC, batch_id DESC LIMIT 1",
                        (ticket["ticket_id"],),
                    ).fetchone()
                    if existing and (existing[0] == record_checksum or existing[1] > updated_at):
                        continue
                conn.execute(
                    "INSERT INTO staging.ticket_ingest("
                    "batch_id, ticket_id, source_updated_at, record_checksum, payload"
                    ") VALUES (%s, %s, %s, %s, %s) "
                    "ON CONFLICT (batch_id, ticket_id) DO UPDATE SET "
                    "source_updated_at = EXCLUDED.source_updated_at, "
                    "record_checksum = EXCLUDED.record_checksum, payload = EXCLUDED.payload, "
                    "ingested_at = now() "
                    "WHERE staging.ticket_ingest.record_checksum <> EXCLUDED.record_checksum",
                    (
                        batch_id,
                        ticket["ticket_id"],
                        updated_at,
                        record_checksum,
                        Jsonb(_json_payload(ticket)),
                    ),
                )
                if existing is None:
                    inserted += 1
                elif existing[0] != record_checksum:
                    updated += 1
                watermark_after = max(filter(None, (watermark_after, updated_at)))
            if watermark_after is not None:
                conn.execute(
                    "INSERT INTO audit.pipeline_watermarks(source_name, watermark_at) "
                    "VALUES (%s, %s) ON CONFLICT (source_name) DO UPDATE SET "
                    "watermark_at = EXCLUDED.watermark_at, "
                    "updated_at = now()",
                    (source_name, watermark_after),
                )
            status = "partial" if quarantined else "succeeded"
            conn.execute(
                "UPDATE audit.pipeline_runs SET status = %s, inserted_count = %s, "
                "updated_count = %s, quarantined_count = %s, watermark_after = %s, "
                "finished_at = now() WHERE run_id = %s",
                (status, inserted, updated, quarantined, watermark_after, run_id),
            )
        LOGGER.info("pipeline_run_completed run_id=%s status=%s", run_id, status)
        return PipelineResult(
            run_id,
            batch_id,
            status,
            inserted,
            updated,
            quarantined,
            watermark_before,
            watermark_after,
        )
    except psycopg.Error as error:
        conn.rollback()
        conn.execute(
            "UPDATE audit.pipeline_runs SET status = 'failed', error_message = %s, "
            "finished_at = now() WHERE run_id = %s",
            (str(error), run_id),
        )
        conn.commit()
        raise


def status(conn: psycopg.Connection[Any]) -> list[dict[str, object]]:
    """Return recent pipeline runs for operational inspection."""
    rows = conn.execute(
        "SELECT run_id, batch_id, status, inserted_count, updated_count, quarantined_count, "
        "watermark_before, watermark_after FROM audit.pipeline_runs "
        "ORDER BY started_at DESC LIMIT 20"
    ).fetchall()
    fields = (
        "run_id",
        "batch_id",
        "status",
        "inserted_count",
        "updated_count",
        "quarantined_count",
        "watermark_before",
        "watermark_after",
    )
    return [dict(zip(fields, row, strict=True)) for row in rows]
