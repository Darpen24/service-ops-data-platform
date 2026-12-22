select
    activity_date,
    sum(ticket_count) as ticket_count,
    sum(total_resolution_minutes)::numeric / nullif(sum(resolved_ticket_count), 0) as average_resolution_minutes,
    sum(breached_ticket_count) as breached_ticket_count,
    sum(open_breached_ticket_count) as open_breached_ticket_count
from {{ ref('int_team_daily_performance') }}
group by 1
