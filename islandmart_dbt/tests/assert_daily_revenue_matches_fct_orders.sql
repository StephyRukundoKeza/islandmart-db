-- Fails if the daily revenue mart doesn't add up to the same total as fct_orders
with mart as (
    select sum(revenue_mur) as total from {{ ref('mart_daily_revenue') }}
),

facts as (
    select sum(sales_amount_mur) as total from {{ ref('fct_orders') }}
)

select
    mart.total  as mart_total,
    facts.total as facts_total
from mart
cross join facts
where mart.total != facts.total
