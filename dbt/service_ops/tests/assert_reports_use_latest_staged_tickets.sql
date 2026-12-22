-- Every ticket the pipeline staged must reach the reports in its latest version.
select s.ticket_id
from {{ source('staging', 'ticket_ingest') }} as s
left join {{ ref('fct_tickets') }} as t on s.ticket_id = t.ticket_id
where t.ticket_id is null or t.updated_at < s.source_updated_at
