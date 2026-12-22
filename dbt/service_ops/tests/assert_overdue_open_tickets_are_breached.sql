-- An open ticket that is past its deadline must count as an SLA breach.
select ticket_id
from {{ ref('fct_tickets') }}
where resolved_at is null
    and created_at + sla_target_hours * interval '1 hour' < {{ as_of() }}
    and is_sla_breached is not true
