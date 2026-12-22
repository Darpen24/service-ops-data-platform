select team_id, team_name, region from {{ ref('stg_teams') }}
union all
-- Imported tickets carry the team name itself, so it can be missing from the team list.
select distinct
    t.assigned_team_id as team_id,
    t.assigned_team_id as team_name,
    null as region
from {{ ref('stg_tickets') }} as t
where not exists (select 1 from {{ ref('stg_teams') }} as k where k.team_id = t.assigned_team_id)
