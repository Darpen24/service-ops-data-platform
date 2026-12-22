select
    assigned_team_id,
    count(*) as ticket_count,
    avg(resolution_minutes) as average_resolution_minutes,
    count(*) filter (where is_sla_breached) as breached_ticket_count,
    count(*) filter (where is_sla_breached and is_open) as open_breached_ticket_count,
    {{ safe_divide("count(*) filter (where is_sla_breached)", "count(*)") }} as sla_breach_rate
from {{ ref('fct_tickets') }}
group by 1
