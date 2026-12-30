-- Products whose label once named a numbered dye and whose current label names none.
-- A product that dropped dyes and later brought them back is not listed.
with last_drop as (
    select *
    from {{ ref('fct_ingredient_changes') }}
    where dropped_all_dyes
    qualify row_number() over (partition by barcode order by version desc) = 1
)

select
    d.barcode,
    p.product_name,
    p.brand,
    p.brand_owner,
    p.category,
    d.seen_on as dye_free_label_seen,
    p.last_verified,
    -- "Artificial color" without a number can still be a dye, so the site should say so.
    {{ contains_pattern('upper(p.current_ingredients)', 'ARTIFICIAL COLOR|COLORS? ADDED|ADDED COLOR') }} as unnamed_color_remains,
    d.old_ingredients,
    p.current_ingredients
from last_drop as d
inner join {{ ref('dim_products') }} as p using (barcode)
where not {{ may_have_dye('p.current_ingredients') }}
