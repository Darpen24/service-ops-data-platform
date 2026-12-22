with known as (
    select
        s.subcategory_id,
        s.subcategory_name,
        c.category_id,
        c.category_name
    from {{ source('raw', 'subcategories') }} as s
    inner join {{ source('raw', 'categories') }} as c on s.category_id = c.category_id
)

select * from known
union all
-- Imported tickets carry the category name itself, so it can be missing from the list.
select distinct
    t.subcategory_id,
    t.subcategory_id as subcategory_name,
    t.category_id,
    t.category_id as category_name
from {{ ref('stg_tickets') }} as t
where not exists (select 1 from known as k where k.subcategory_id = t.subcategory_id)
