with source as (
    select * from {{ source('islandmart', 'orders') }}
)

select
    order_id,
    customer_id,
    store_id,
    ordered_at,
    status as current_status,
    updated_at
from source
