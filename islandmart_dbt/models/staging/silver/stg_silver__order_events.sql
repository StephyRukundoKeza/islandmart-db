with source as (
    select * from {{ source('silver', 'order_events') }}
)

select
    event_id,
    order_id,
    store_id,
    stage,
    event_time,
    event_date
from source
