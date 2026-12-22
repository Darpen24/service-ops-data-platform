-- The daily, team and SLA reports must agree on the number of breached tickets.
with totals as (
    select
        (select count(*) from {{ ref('fct_tickets') }} where is_sla_breached) as tickets,
        (select coalesce(sum(breached_ticket_count), 0) from {{ ref('mart_sla_analysis') }}) as sla,
        (select coalesce(sum(breached_ticket_count), 0) from {{ ref('mart_service_operations_daily') }}) as daily,
        (select coalesce(sum(breached_ticket_count), 0) from {{ ref('mart_team_performance') }}) as team
)

select * from totals where tickets <> sla or tickets <> daily or tickets <> team
