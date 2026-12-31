with source as (
    select * from {{ source('islandmart', 'inventory') }}
)

select
    store_id,
    product_id,
    stock_qty as stock_on_hand,
    updated_at
from source
