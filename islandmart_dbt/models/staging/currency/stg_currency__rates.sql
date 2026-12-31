with source as (
    select * from {{ source('currency', 'currency_rates') }}
)

select
    cast(date as date)           as rate_date,
    base                         as base_currency,
    quote                        as quote_currency,
    cast(rate as decimal(12, 4)) as rate
from source
