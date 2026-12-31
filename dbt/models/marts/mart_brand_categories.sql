-- One row per brand and category, for brands with 20 or more products. Brands are only compared within a category,
-- because a candy brand would always lose to a vegetable brand.
with products as (
    select
        p.barcode,
        {{ brand_key('p.brand') }} as brand_key,
        p.brand,
        coalesce(nullif(p.category, ''), 'Other') as category,
        p.last_verified,
        p.real_changes,
        p.has_dye_now,
        h.grade,
        d.barcode is not null as dropped_dyes
    from {{ ref('dim_products') }} as p
    inner join {{ ref('mart_health') }} as h using (barcode)
    left join {{ ref('mart_dye_removals') }} as d using (barcode)
    where p.brand is not null
),

large as (
    select brand_key
    from products
    where brand_key not in ('', 'NOT A BRANDED ITEM', 'NO BRAND', 'UNBRANDED', 'NONE', 'VARIOUS', 'MULTIPLE', 'GENERIC', 'OTHER', 'N A')
    group by brand_key
    having count(*) >= {{ var('min_brand_products', 20) }}
),

-- The spelling used most often.
spelling as (
    select brand_key, brand
    from products
    group by brand_key, brand
    qualify row_number() over (partition by brand_key order by count(*) desc, brand) = 1
)

select
    brand_key || ' | ' || category as brand_category_id,
    brand_key,
    s.brand as brand_name,
    category,
    count(*) as products,
    count(case when last_verified >= '2024-01-01' then 1 end) as recent_labels,
    count(grade) as graded,
    count(case when grade = 'A' then 1 end) as grade_a,
    count(case when grade = 'B' then 1 end) as grade_b,
    count(case when grade = 'C' then 1 end) as grade_c,
    count(case when grade = 'D' then 1 end) as grade_d,
    count(case when grade = 'E' then 1 end) as grade_e,
    count(case when real_changes > 0 then 1 end) as changed_products,
    sum(real_changes) as real_changes,
    count(case when has_dye_now then 1 end) as has_dye_now,
    count(case when dropped_dyes then 1 end) as dropped_dyes
from products
inner join large using (brand_key)
inner join spelling as s using (brand_key)
group by brand_key, s.brand, category
