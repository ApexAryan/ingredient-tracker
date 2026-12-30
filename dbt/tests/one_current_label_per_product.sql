-- Every product with an ingredient list has exactly one current label.
select barcode
from {{ ref('stg_ingredient_versions') }}
group by barcode
having count(case when is_current then 1 end) <> 1
