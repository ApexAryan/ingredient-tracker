-- A brand's grades must add up to its graded products, and no count can be larger than its products.
select brand_key, category
from {{ ref('mart_brand_categories') }}
where grade_a + grade_b + grade_c + grade_d + grade_e <> graded
    or graded > products
    or recent_labels > products
    or changed_products > products
    or real_changes < changed_products
