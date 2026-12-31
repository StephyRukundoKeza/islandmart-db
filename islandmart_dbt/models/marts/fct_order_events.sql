{{ config(
    materialized='incremental',
    unique_key='event_id',
    incremental_strategy='delete+insert'
) }}

with events as (
    select * from {{ ref('stg_silver__order_events') }}

    {% if is_incremental() %}
    -- only events at or after the newest one already here; the unique key makes the overlap safe
        where event_time >= (select max(loaded.event_time) from {{ this }} as loaded)
    {% endif %}
),

orders as (
    select
        order_id,
        customer_id
    from {{ ref('stg_islandmart__orders') }}
)

select
    events.event_id,
    events.order_id,
    orders.customer_id,
    events.store_id                     as store_key,
    {{ date_key('events.event_date') }} as date_key,
    events.stage,
    events.event_time
from events
left join orders on events.order_id = orders.order_id
