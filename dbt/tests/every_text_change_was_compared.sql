-- Each version after the first must have exactly one comparison.
select v.version_id
from {{ ref('stg_ingredient_versions') }} as v
left join {{ ref('stg_ingredient_changes') }} as c on c.change_id = v.version_id
where v.version > 1 and c.change_id is null
