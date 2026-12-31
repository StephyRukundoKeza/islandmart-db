-- Fails if a currency pair has more than one rate on the same day
select
    rate_date,
    base_currency,
    quote_currency,
    count(*) as rows_found
from {{ ref('stg_currency__rates') }}
group by rate_date, base_currency, quote_currency
having count(*) > 1
