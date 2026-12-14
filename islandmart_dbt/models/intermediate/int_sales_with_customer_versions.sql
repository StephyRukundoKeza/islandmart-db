with sales as (
    select * from {{ ref('stg_islandmart__sales') }}
),

customer_versions as (
    select
        dbt_scd_id                                       as customer_version_id,
        customer_id,
        case
            when row_number() over (partition by customer_id order by dbt_valid_from) = 1
                then timestamptz '1900-01-01'
            else dbt_valid_from
        end                                              as valid_from,
        coalesce(dbt_valid_to, timestamptz '9999-12-31') as valid_to
    from {{ ref('customers_snapshot') }}
)

select
    sales.sale_id,
    sales.sale_date,
    sales.product_id,
    sales.customer_id,
    sales.store_id,
    sales.quantity,
    sales.unit_price_mur,
    customer_versions.customer_version_id
from sales
left join customer_versions
    on
        sales.customer_id = customer_versions.customer_id
        and sales.sale_date >= customer_versions.valid_from
        and sales.sale_date < customer_versions.valid_to
