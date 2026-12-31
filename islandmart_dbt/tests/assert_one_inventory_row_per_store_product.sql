-- Fails if a product appears more than once in the same store
select
    store_id,
    product_id,
    count(*) as rows_found
from {{ ref('stg_islandmart__inventory') }}
group by store_id, product_id
having count(*) > 1
