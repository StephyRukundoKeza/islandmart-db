-- Data contract: every product must have a real size, so buyers can check it fits
select
    product_id,
    title,
    width_cm,
    height_cm,
    depth_cm
from {{ ref('stg_dummyjson__products') }}
where width_cm <= 0 or height_cm <= 0 or depth_cm <= 0
