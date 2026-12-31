select
    fct_orders.date_key,
    fct_orders.store_key,
    dim_store.store_name,
    count(*)                         as sales_lines,
    sum(fct_orders.quantity)         as units_sold,
    sum(fct_orders.sales_amount_mur) as revenue_mur
from {{ ref('fct_orders') }} as fct_orders
left join {{ ref('dim_store') }} as dim_store
    on fct_orders.store_key = dim_store.store_key
group by
    fct_orders.date_key,
    fct_orders.store_key,
    dim_store.store_name
