select
    year(seen_on) as year_seen,
    count(*) as real_changes,
    count(distinct barcode) as products_changed,
    count(*) filter (where dropped_all_dyes) as dropped_all_dyes,
    count(*) filter (where gained_dyes) as gained_dyes
from {{ ref('fct_ingredient_changes') }}
group by 1
