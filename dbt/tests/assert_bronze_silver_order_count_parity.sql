SELECT
    b.bronze_count,
    s.silver_count
FROM (SELECT COUNT(*) AS bronze_count FROM {{ source('bronze', 'raw_orders') }}) AS b
CROSS JOIN (SELECT COUNT(*) AS silver_count FROM {{ ref('orders') }}) AS s
WHERE b.bronze_count <> s.silver_count
