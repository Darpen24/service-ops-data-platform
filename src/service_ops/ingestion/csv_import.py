"""Import tickets from a CSV export, using a mapping file to name the columns."""

from __future__ import annotations

import csv
import hashlib
import tomllib
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import psycopg

from service_ops.ingestion.pipeline import PipelineResult, RejectedRecord, run_records

REQUIRED_COLUMNS = ("ticket_id", "created_at", "updated_at", "resolved_at", "priority", "status")
OPTIONAL_COLUMNS = ("ticket_type", "category", "team")
PRIORITIES = ("P1", "P2", "P3", "P4")


@dataclass(frozen=True)
class ImportConfig:
    """How one export maps to tickets."""

    source_name: str
    timezone: ZoneInfo
    date_formats: tuple[str, ...]
    columns: dict[str, str]
    priorities: dict[str, str]
    sla_target_hours: dict[str, float]


@dataclass
class CsvTickets:
    """Tickets that could be read, and rows that could not."""

    tickets: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[RejectedRecord] = field(default_factory=list)


def load_config(path: Path) -> ImportConfig:
    """Read and check a mapping file."""
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    try:
        source, columns = data["source"], data["columns"]
        config = ImportConfig(
            source_name=source["name"],
            timezone=ZoneInfo(source["timezone"]),
            date_formats=tuple(source["date_formats"]),
            columns=columns,
            priorities={name.lower(): value for name, value in data["priorities"].items()},
            sla_target_hours=data["sla_target_hours"],
        )
    except KeyError as error:
        raise ValueError(f"{path} is missing the setting {error}") from error
    except ZoneInfoNotFoundError as error:
        raise ValueError(f"{path} has an unknown time zone: {source['timezone']}") from error
    missing = [name for name in REQUIRED_COLUMNS if name not in columns]
    unknown = [name for name in columns if name not in REQUIRED_COLUMNS + OPTIONAL_COLUMNS]
    if missing or unknown:
        raise ValueError(f"{path} [columns]: missing {missing}, not supported {unknown}")
    bad = sorted(set(config.priorities.values()) - set(PRIORITIES))
    if bad:
        raise ValueError(f"{path} [priorities] must map to P1 to P4, found {bad}")
    for priority in set(config.priorities.values()):
        if not config.sla_target_hours.get(priority, 0) > 0:
            raise ValueError(f"{path} [sla_target_hours] needs a positive value for {priority}")
    return config


def _parse_date(value: str, column: str, config: ImportConfig) -> datetime | None:
    if not value:
        return None
    for date_format in config.date_formats:
        try:
            local = datetime.strptime(value, date_format)
        except ValueError:
            continue
        return local.replace(tzinfo=config.timezone).astimezone(UTC)
    raise ValueError(f"{column} does not match any of the date_formats")


def _ticket(row: dict[str, str], config: ImportConfig) -> dict[str, Any] | tuple[str, str]:
    """Return a ticket, or the rule and reason why the row was rejected."""
    if not row["ticket_id"]:
        return "required_ticket_id", "ticket_id is required"
    priority = config.priorities.get(row["priority"].lower())
    if priority is None:
        return "unknown_priority", "the priority is not in the [priorities] mapping"
    try:
        created = _parse_date(row["created_at"], config.columns["created_at"], config)
        updated = _parse_date(row["updated_at"], config.columns["updated_at"], config)
        resolved = _parse_date(row["resolved_at"], config.columns["resolved_at"], config)
    except ValueError as error:
        return "invalid_timestamp", str(error)
    if created is None or updated is None:
        return "required_timestamp", "created_at and updated_at are required"
    minutes = None if resolved is None else int((resolved - created).total_seconds() // 60)
    category = row.get("category") or "Uncategorised"
    return {
        "ticket_id": row["ticket_id"],
        "ticket_type": row.get("ticket_type") or "Unknown",
        "created_at": created,
        "updated_at": updated,
        "resolved_at": resolved,
        "priority": priority,
        "status": row["status"],
        "category_id": category,
        "subcategory_id": category,
        "assigned_team_id": row.get("team") or "Unassigned",
        "sla_target_hours": config.sla_target_hours[priority],
        "resolution_minutes": minutes,
        "source_system": config.source_name,
    }


def read_csv_tickets(path: Path, config: ImportConfig) -> CsvTickets:
    """Read the mapped columns only. Rejected rows keep their number and reason, not their text."""
    result = CsvTickets()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, [])
        missing = [column for column in config.columns.values() if column not in header]
        if missing:
            raise ValueError(f"{path} has no column named: {', '.join(missing)}")
        # Jira repeats some column names, for example Comment. The first one is used.
        positions = {name: header.index(column) for name, column in config.columns.items()}
        for number, values in enumerate(reader, start=2):
            if not any(values):
                continue
            row = {
                name: values[position].strip() if position < len(values) else ""
                for name, position in positions.items()
            }
            ticket = _ticket(row, config)
            if isinstance(ticket, tuple):
                rule, reason = ticket
                identifier = row["ticket_id"] or None
                result.rejected.append(RejectedRecord(identifier, rule, reason, {"row": number}))
            else:
                result.tickets.append(ticket)
    return result


def import_csv(conn: psycopg.Connection[Any], path: Path, config: ImportConfig) -> PipelineResult:
    """Stage the tickets of one export. Importing the same file again changes nothing."""
    checksum = hashlib.sha256(path.read_bytes()).hexdigest()
    records = read_csv_tickets(path, config)
    return run_records(
        conn,
        {"tickets": records.tickets},
        f"{config.source_name}-{checksum[:12]}",
        checksum,
        source_name=config.source_name,
        rejected=records.rejected,
        skip_before_watermark=False,
    )
