-- Healthier products close to each product, best first. closeness runs from 0 to 100.
select
    s.swap_id,
    s.barcode,
    h.product_name,
    h.category,
    h.grade,
    h.score,
    s.place,
    s.swap_barcode,
    o.product_name as swap_name,
    o.brand as swap_brand,
    o.category as swap_category,
    o.grade as swap_grade,
    o.score as swap_score,
    s.closeness,
    s.name_match,
    s.ingredient_match,
    s.type_match,
    s.balance_match
from {{ ref('stg_swaps') }} as s
inner join {{ ref('mart_health') }} as h on s.barcode = h.barcode
inner join {{ ref('mart_health') }} as o on s.swap_barcode = o.barcode
