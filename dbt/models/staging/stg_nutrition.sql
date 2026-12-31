-- Per 100 g, or per 100 ml for liquids.
select
    barcode,
    status,
    kcal,
    protein,
    carbs,
    fat,
    saturated_fat,
    trans_fat,
    fiber,
    sugar,
    added_sugar,
    sodium_mg,
    serving_size,
    serving_unit,
    household_serving,
    package_amount,
    package_unit,
    as_prepared
from {{ source('silver', 'nutrition') }}
