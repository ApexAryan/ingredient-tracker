-- One row per brand with 20 or more products, added up from its categories.
select
    brand_key,
    brand_name,
    count(*) as categories,
    sum(products) as products,
    sum(recent_labels) as recent_labels,
    sum(graded) as graded,
    sum(grade_a) as grade_a,
    sum(grade_b) as grade_b,
    sum(grade_c) as grade_c,
    sum(grade_d) as grade_d,
    sum(grade_e) as grade_e,
    sum(changed_products) as changed_products,
    sum(real_changes) as real_changes,
    sum(has_dye_now) as has_dye_now,
    sum(dropped_dyes) as dropped_dyes
from {{ ref('mart_brand_categories') }}
group by brand_key, brand_name
