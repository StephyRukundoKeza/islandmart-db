{{ config(store_failures=true) }}

select
    table_schema,
    table_name,
    column_name
from information_schema.columns
where
    table_schema = 'main'
    and lower(column_name) in ('email', 'phone', 'first_name', 'last_name', 'address')
