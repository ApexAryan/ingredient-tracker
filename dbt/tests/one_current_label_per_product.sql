-- Every product with an ingredient list has exactly one current label.
select barcode
from {{ ref('stg_ingredient_versions') }}
group by barcode
having count(*) filter (where is_current) <> 1
