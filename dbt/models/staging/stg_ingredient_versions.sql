select
    barcode || '-' || version as version_id,
    barcode,
    version,
    ingredients,
    first_seen,
    last_seen,
    replaced_on,
    is_current
from {{ source('silver', 'ingredient_versions') }}
