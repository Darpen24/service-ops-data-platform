from datetime import UTC, datetime, timedelta

from service_ops.lakehouse.contracts import (
    deduplicate_ticket_records,
    gold_priority_metrics,
    silver_ticket,
)


def test_silver_quarantines_invalid_and_deduplicates_latest() -> None:
    created = datetime(2024, 1, 1, tzinfo=UTC)
    invalid, reason = silver_ticket(
        {"ticket_id": "x", "created_at": created, "updated_at": created - timedelta(minutes=1)}
    )
    assert invalid is None
    assert reason == "ticket_timestamp_order"
    records = [
        {"ticket_id": "x", "updated_at": created},
        {"ticket_id": "x", "updated_at": created + timedelta(minutes=1)},
    ]
    assert deduplicate_ticket_records(records) == [records[1]]


def test_gold_counts_open_tickets_past_their_deadline() -> None:
    now = datetime(2024, 1, 2, tzinfo=UTC)
    base = {"priority": "P1", "sla_target_hours": 4, "resolution_minutes": None}
    records = [
        {**base, "created_at": now - timedelta(hours=5)},
        {**base, "created_at": now - timedelta(hours=3)},
        {**base, "created_at": now - timedelta(hours=9), "resolution_minutes": 60},
    ]
    assert gold_priority_metrics(records, as_of=now) == [
        {"priority": "P1", "ticket_count": 3, "breached_ticket_count": 1}
    ]
