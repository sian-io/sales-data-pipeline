SELECT 'shipped_before_ordered' AS violation, order_id::text AS record_key
FROM {{ ref('orders') }}
WHERE shipped_at IS NOT NULL AND shipped_at < ordered_at

UNION ALL

SELECT 'delivered_before_shipped' AS violation, order_id::text AS record_key
FROM {{ ref('orders') }}
WHERE delivered_at IS NOT NULL AND shipped_at IS NOT NULL AND delivered_at < shipped_at

UNION ALL

SELECT 'delivered_without_shipped' AS violation, order_id::text AS record_key
FROM {{ ref('orders') }}
WHERE delivered_at IS NOT NULL AND shipped_at IS NULL

UNION ALL

SELECT 'ordered_at_batch_date_mismatch' AS violation, order_id::text AS record_key
FROM {{ ref('orders') }}
WHERE CAST(ordered_at AS date) <> batch_date

UNION ALL

SELECT 'duplicate_order_item_line' AS violation, order_id::text || ':' || line_number::text AS record_key
FROM {{ ref('order_items') }}
GROUP BY order_id, line_number
HAVING COUNT(*) > 1

UNION ALL

SELECT 'invalid_customer_state_length' AS violation, customer_id::text AS record_key
FROM {{ ref('customers') }}
WHERE state !~ '^[A-Z]{2}$'

UNION ALL

SELECT 'invalid_provider_state_length' AS violation, provider_id::text AS record_key
FROM {{ ref('providers') }}
WHERE state !~ '^[A-Z]{2}$'
