-- The latest staged version of each ticket, whichever batch or import it came from.
with latest as (
    select distinct on (ticket_id)
        ticket_id,
        payload,
        source_updated_at,
        ingested_at
    from {{ source('staging', 'ticket_ingest') }}
    order by ticket_id, source_updated_at desc, ingested_at desc, batch_id desc
)

select
    ticket_id,
    payload ->> 'ticket_type' as ticket_type,
    (payload ->> 'created_at')::timestamptz as created_at,
    source_updated_at as updated_at,
    (payload ->> 'first_response_at')::timestamptz as first_response_at,
    (payload ->> 'in_progress_at')::timestamptz as in_progress_at,
    (payload ->> 'resolved_at')::timestamptz as resolved_at,
    (payload ->> 'closed_at')::timestamptz as closed_at,
    payload ->> 'priority' as priority,
    payload ->> 'category_id' as category_id,
    payload ->> 'subcategory_id' as subcategory_id,
    payload ->> 'assigned_team_id' as assigned_team_id,
    payload ->> 'customer_id' as customer_id,
    payload ->> 'business_unit' as business_unit,
    payload ->> 'region' as region,
    payload ->> 'channel' as channel,
    payload ->> 'status' as status,
    (payload ->> 'sla_target_hours')::numeric as sla_target_hours,
    (payload ->> 'first_response_minutes')::integer as first_response_minutes,
    (payload ->> 'resolution_minutes')::integer as resolution_minutes,
    (payload ->> 'reopened_count')::integer as reopened_count,
    (payload ->> 'escalation_count')::integer as escalation_count,
    (payload ->> 'satisfaction_score')::integer as satisfaction_score,
    payload ->> 'source_system' as source_system,
    ingested_at
from latest
