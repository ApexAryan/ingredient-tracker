select p.barcode
from {{ ref('dim_products') }} as p
left join {{ ref('mart_health') }} as h using (barcode)
where h.barcode is null
   or (h.grade is null) = (h.grade_status = 'ok')
