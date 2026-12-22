select
    created_at::date as activity_date,
    assigned_team_id,
    count(*) as ticket_count,
    sum(resolution_minutes) as total_resolution_minutes,
    count(resolution_minutes) as resolved_ticket_count,
    avg(resolution_minutes) as average_resolution_minutes,
    count(*) filter (where is_sla_breached) as breached_ticket_count,
    count(*) filter (where is_sla_breached and is_open) as open_breached_ticket_count
from {{ ref('int_ticket_sla') }}
group by 1, 2
