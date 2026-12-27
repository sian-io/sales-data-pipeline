SELECT 'invalid_product_price_or_cost' AS violation, product_id::text AS record_key
FROM {{ ref('products') }}
WHERE unit_cost < 0 OR catalog_price <= unit_cost

UNION ALL

SELECT 'invalid_order_item_quantity_or_price' AS violation, order_id::text || ':' || line_number::text AS record_key
FROM {{ ref('order_items') }}
WHERE quantity <= 0 OR unit_price < 0

UNION ALL

SELECT 'payment_reconciliation_mismatch' AS violation, o.order_id::text AS record_key
FROM {{ ref('orders') }} AS o
LEFT JOIN {{ ref('payments') }} AS p
    ON p.order_id = o.order_id
LEFT JOIN (
    SELECT
        order_id,
        SUM(quantity * unit_price) AS items_subtotal
    FROM {{ ref('order_items') }}
    GROUP BY order_id
) AS oi
    ON oi.order_id = o.order_id
WHERE p.order_id IS NULL
    OR oi.order_id IS NULL
    OR ABS(p.amount - (COALESCE(oi.items_subtotal, 0) + o.shipping_fee)) > 0.00
