-- Resolved tickets are measured to their resolution, open tickets up to now (or the as_of var).
with measured as (
    select
        ticket_id,
        assigned_team_id,
        priority,
        created_at,
        resolution_minutes,
        sla_target_hours,
        resolved_at is null as is_open,
        coalesce(
            resolution_minutes,
            extract(epoch from coalesce(resolved_at, {{ as_of() }}) - created_at) / 60
        ) as elapsed_minutes
    from {{ ref('stg_tickets') }}
)

select
    *,
    elapsed_minutes > sla_target_hours * 60 as is_sla_breached
from measured
