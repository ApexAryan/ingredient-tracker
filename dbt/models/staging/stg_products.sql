select
    barcode,
    product_name,
    coalesce(brand_name, brand_owner) as brand,
    brand_owner,
    branded_food_category as category,
    package_weight,
    food_service,
    latest_fdc_id,
    first_seen,
    last_verified,
    records as record_count,
    ingredient_versions as version_count
from {{ source('silver', 'products') }}
