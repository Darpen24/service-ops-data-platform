"""CSV mapping tests that need no database."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from service_ops.ingestion.csv_import import load_config, read_csv_tickets

ROOT = Path(__file__).resolve().parents[2]
EXPORT = ROOT / "data" / "sample" / "jira" / "export_example.csv"
CONFIG = ROOT / "config" / "jira_csv.toml"


def test_jira_export_is_mapped_and_bad_rows_are_rejected() -> None:
    result = read_csv_tickets(EXPORT, load_config(CONFIG))
    assert [ticket["ticket_id"] for ticket in result.tickets] == [
        "IT-101",
        "IT-102",
        "IT-103",
        "IT-104",
    ]
    first = result.tickets[0]
    assert first["priority"] == "P3"
    assert first["sla_target_hours"] == 24
    assert first["created_at"] == datetime(2026, 12, 1, 9, 0, tzinfo=UTC)
    assert first["resolution_minutes"] == 150
    assert result.tickets[1]["resolved_at"] is None
    assert result.tickets[3]["assigned_team_id"] == "Unassigned"
    assert [(row.identifier, row.rule) for row in result.rejected] == [
        ("IT-105", "unknown_priority"),
        ("IT-106", "invalid_timestamp"),
    ]


def test_personal_text_is_not_imported() -> None:
    result = read_csv_tickets(EXPORT, load_config(CONFIG))
    stored = repr(result.tickets) + repr(result.rejected)
    for private in ("Example Person", "Reset my password", "first comment", "not in the mapping"):
        assert private not in stored


def test_local_time_is_converted_to_utc(tmp_path: Path) -> None:
    config = tmp_path / "berlin.toml"
    config.write_text(
        CONFIG.read_text(encoding="utf-8").replace('"UTC"', '"Europe/Berlin"'), encoding="utf-8"
    )
    result = read_csv_tickets(EXPORT, load_config(config))
    assert result.tickets[0]["created_at"] == datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def test_missing_column_is_named(tmp_path: Path) -> None:
    export = tmp_path / "short.csv"
    export.write_text("Issue key,Status\nIT-1,Open\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Created"):
        read_csv_tickets(export, load_config(CONFIG))
