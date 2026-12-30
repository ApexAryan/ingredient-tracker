-- One row per product: what it is, its current ingredients and how much it has changed.
with current_label as (
    select barcode, ingredients
    from {{ ref('stg_ingredient_versions') }}
    where is_current
),

changes as (
    select
        barcode,
        count(*) filter (where is_real) as real_changes,
        max(seen_on) filter (where is_real) as last_real_change_seen
    from {{ ref('stg_ingredient_changes') }}
    group by barcode
)

select
    p.barcode,
    p.product_name,
    p.brand,
    p.brand_owner,
    p.category,
    p.package_weight,
    l.ingredients as current_ingredients,
    coalesce({{ has_dye('l.ingredients') }}, false) as has_dye_now,
    p.first_seen,
    p.last_verified,
    p.version_count,
    coalesce(c.real_changes, 0) as real_changes,
    c.last_real_change_seen
from {{ ref('stg_products') }} as p
left join current_label as l using (barcode)
left join changes as c using (barcode)
