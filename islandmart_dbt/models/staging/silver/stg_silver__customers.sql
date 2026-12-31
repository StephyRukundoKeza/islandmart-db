with source as (
    select * from {{ source('silver', 'customers') }}
)

select
    customer_id,
    email_hash,
    town,
    district,
    loyalty_tier,
    updated_at
from source
