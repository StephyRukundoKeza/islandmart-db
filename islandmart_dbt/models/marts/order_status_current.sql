{% set stuck_after_hours = var('stuck_after_hours', 24) %}

with orders as (
    select * from {{ ref('stg_islandmart__orders') }}
),

latest_event as (
    select
        order_id,
        stage,
        event_time
    from {{ ref('fct_order_events') }}
    qualify row_number() over (partition by order_id order by event_time desc) = 1
),

stores as (
    select
        store_key,
        store_name
    from {{ ref('dim_store') }}
),

current_state as (
    select
        orders.order_id,
        orders.customer_id,
        orders.store_id as store_key,
        orders.ordered_at,
        case
            when latest_event.event_time > orders.updated_at then latest_event.stage
            else orders.current_status
        end             as current_status,
        case
            when latest_event.event_time > orders.updated_at then latest_event.event_time
            else orders.updated_at
        end             as status_since
    from orders
    left join latest_event on orders.order_id = latest_event.order_id
)

select
    current_state.order_id,
    current_state.customer_id,
    current_state.store_key,
    stores.store_name,
    current_state.ordered_at,
    current_state.current_status,
    current_state.status_since,
    date_diff('hour', current_state.status_since, current_timestamp)                               as hours_in_status,
    current_state.current_status != 'delivered'
    and date_diff('hour', current_state.status_since, current_timestamp) > {{ stuck_after_hours }} as is_stuck
from current_state
left join stores on current_state.store_key = stores.store_key
