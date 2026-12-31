select
    barcode || '-' || place as swap_id,
    barcode,
    place,
    swap_barcode,
    closeness,
    name_match,
    ingredient_match,
    type_match,
    balance_match
from {{ source('silver', 'swaps') }}
