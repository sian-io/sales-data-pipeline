SELECT
    md5('order_item|' || oi.order_id::text || '|' || oi.line_number::text) AS order_item_key,
    oi.order_id,
    oi.line_number,
    oi.batch_date,
    TO_CHAR(o.ordered_at::date, 'YYYYMMDD')::integer AS order_date_key,
    dc.customer_key,
    ds.seller_key,
    dp.product_key,
    o.status AS order_status,
    (o.status = 'Cancelled') AS is_cancelled,
    (o.status = 'Returned') AS is_returned,
    oi.quantity,
    dp.catalog_price AS catalog_unit_price,
    oi.unit_price,
    dp.unit_cost,
    ROUND(((dp.catalog_price - oi.unit_price) * oi.quantity)::numeric, 2) AS discount_amount,
    ROUND((oi.quantity * oi.unit_price)::numeric, 2) AS line_revenue,
    ROUND((oi.quantity * dp.unit_cost)::numeric, 2) AS line_cost,
    ROUND((oi.quantity * oi.unit_price)::numeric, 2)
        - ROUND((oi.quantity * dp.unit_cost)::numeric, 2) AS line_profit
FROM {{ ref('order_items') }} AS oi
INNER JOIN {{ ref('orders') }} AS o
    ON o.order_id = oi.order_id
INNER JOIN {{ ref('dim_customer') }} AS dc
    ON dc.customer_id = o.customer_id
INNER JOIN {{ ref('dim_seller') }} AS ds
    ON ds.seller_id = o.seller_id
INNER JOIN {{ ref('dim_product') }} AS dp
    ON dp.product_id = oi.product_id
    AND oi.batch_date >= dp.effective_from
    AND oi.batch_date < dp.effective_to
