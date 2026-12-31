{% set breakage_warning_threshold = var('breakage_warning_threshold', 5) %}

with reviews as (
    select * from {{ ref('stg_dummyjson__product_reviews') }}
),

products as (
    select
        product_id,
        title
    from {{ ref('stg_dummyjson__products') }}
),

classified as (
    select
        product_id,
        coalesce(
            lower(comment) similar to '.*(broken|damaged|cracked|smashed|shattered).*', false
        )                                                                             as is_breakage,
        coalesce(lower(comment) like '%not as described%', false)                     as is_not_as_described,
        coalesce(lower(comment) similar to '.*(poor quality|disappointing).*', false) as is_poor_quality,
        rating <= 2                                                                   as is_low_rating
    from reviews
),

counts as (
    select
        product_id,
        count(*)                                    as reviews,
        count(*) filter (where is_breakage)         as breakage_reports,
        count(*) filter (where is_not_as_described) as not_as_described_reports,
        count(*) filter (where is_poor_quality)     as poor_quality_reports,
        count(*) filter (where is_low_rating)       as low_rating_reviews
    from classified
    group by product_id
)

select
    products.product_id,
    products.title,
    counts.reviews,
    counts.breakage_reports,
    counts.not_as_described_reports,
    counts.poor_quality_reports,
    counts.low_rating_reviews,
    counts.breakage_reports > {{ breakage_warning_threshold }}       as show_breakage_warning,
    case
        when counts.breakage_reports > {{ breakage_warning_threshold }}
            then counts.breakage_reports || ' customers reported this item arrived damaged'
    end                                                              as warning_text,
    counts.not_as_described_reports > 0                              as check_size_and_description,
    counts.poor_quality_reports > 0 or counts.low_rating_reviews > 0 as check_quality
from products
inner join counts on products.product_id = counts.product_id
