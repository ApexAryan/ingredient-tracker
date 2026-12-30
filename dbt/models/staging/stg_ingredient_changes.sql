select
    barcode || '-' || version as change_id,
    barcode,
    version,
    seen_on,
    kind,
    is_real,
    added,
    removed,
    lost_organic,
    old_ingredients,
    new_ingredients
from {{ source('silver', 'ingredient_changes') }}
