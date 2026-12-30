-- One row per ingredient added, removed or no longer organic, for "who removed X?" searches.
with items as (
    select change_id, barcode, seen_on, 'added' as direction, ingredient
    from {{ ref('stg_ingredient_changes') }}
    {{ each_ingredient('added') }}
    where is_real
    union all
    select change_id, barcode, seen_on, 'removed', ingredient
    from {{ ref('stg_ingredient_changes') }}
    {{ each_ingredient('removed') }}
    where is_real
    union all
    -- Tracked on its own, so it counts even when nothing else on the label changed.
    select change_id, barcode, seen_on, 'lost_organic', ingredient
    from {{ ref('stg_ingredient_changes') }}
    {{ each_ingredient('lost_organic') }}
)

select
    change_id || '-' || direction || '-' || ingredient as item_id,
    change_id,
    barcode,
    seen_on,
    direction,
    ingredient,
    {{ has_dye('ingredient') }} as is_dye
from items
