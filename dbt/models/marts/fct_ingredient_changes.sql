-- One row per real ingredient change. seen_on is when USDA first showed the new label,
-- which can be later than the day the recipe changed.
select
    change_id,
    barcode,
    version,
    seen_on,
    kind,
    added,
    removed,
    lost_organic,
    {{ has_dye('old_ingredients') }} and not {{ has_dye('new_ingredients') }} as dropped_all_dyes,
    {{ has_dye('new_ingredients') }} and not {{ has_dye('old_ingredients') }} as gained_dyes,
    old_ingredients,
    new_ingredients
from {{ ref('stg_ingredient_changes') }}
where is_real
