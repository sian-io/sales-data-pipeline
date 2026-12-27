WITH product_current_counts AS (
    SELECT
        product_id,
        COUNT(*) FILTER (WHERE is_current) AS current_count
    FROM {{ ref('dim_product') }}
    GROUP BY product_id
),
window_checks AS (
    SELECT
        product_id,
        effective_from,
        effective_to,
        LEAD(effective_from) OVER (PARTITION BY product_id ORDER BY effective_from) AS next_effective_from
    FROM {{ ref('dim_product') }}
)
SELECT
    'invalid_current_count' AS violation_type,
    product_id::text AS detail
FROM product_current_counts
WHERE current_count <> 1

UNION ALL

SELECT
    'invalid_date_range' AS violation_type,
    product_id::text || '|' || effective_from::text || '>=' || effective_to::text AS detail
FROM window_checks
WHERE effective_from >= effective_to

UNION ALL

SELECT
    'non_contiguous_window' AS violation_type,
    product_id::text || '|' || effective_to::text || '<>' || next_effective_from::text AS detail
FROM window_checks
WHERE next_effective_from IS NOT NULL
  AND next_effective_from <> effective_to
