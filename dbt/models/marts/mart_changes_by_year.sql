select
    year(seen_on) as year_seen,
    count(*) as real_changes,
    count(distinct barcode) as products_changed,
    count(case when dropped_all_dyes then 1 end) as dropped_all_dyes,
    count(case when gained_dyes then 1 end) as gained_dyes
from {{ ref('fct_ingredient_changes') }}
group by 1
