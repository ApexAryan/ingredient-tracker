-- The totals on products must add up to the change table.
select p.total as on_products, c.total as in_changes
from (select sum(real_changes) as total from {{ ref('dim_products') }}) as p
cross join (select count(*) as total from {{ ref('fct_ingredient_changes') }}) as c
where p.total <> c.total
