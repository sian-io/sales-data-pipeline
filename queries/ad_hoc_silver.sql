-- Ad-hoc OLTP queries against the normalized 3NF Silver layer.

-- 1. Order detail lookup (defaults to the earliest order_id in silver.orders)
SELECT
    o.order_id,
    o.batch_date,
    o.status,
    o.ordered_at,
    o.shipped_at,
    o.delivered_at,
    c.first_name || ' ' || c.last_name AS customer_name,
    c.segment AS customer_segment,
    s.first_name || ' ' || s.last_name AS seller_name,
    s.region AS seller_region,
    p.method AS payment_method,
    p.installments,
    p.amount AS payment_amount,
    p.paid_at,
    oi.line_number,
    pr.sku,
    pr.product_name,
    cat.category_name,
    oi.quantity,
    oi.unit_price,
    oi.quantity * oi.unit_price AS line_total
FROM silver.orders o
JOIN silver.customers c ON c.customer_id = o.customer_id
JOIN silver.sellers s ON s.seller_id = o.seller_id
LEFT JOIN silver.payments p ON p.order_id = o.order_id
JOIN silver.order_items oi ON oi.order_id = o.order_id
JOIN silver.products pr ON pr.product_id = oi.product_id
JOIN silver.categories cat ON cat.category_id = pr.category_id
WHERE o.order_id = (SELECT MIN(order_id) FROM silver.orders)
ORDER BY oi.line_number;

-- 2. Customer order history (most active customers)
SELECT
    c.customer_id,
    c.first_name || ' ' || c.last_name AS customer_name,
    c.segment,
    c.state,
    COUNT(DISTINCT o.order_id) AS total_orders,
    COUNT(DISTINCT o.order_id) FILTER (WHERE o.status = 'Cancelled') AS cancelled_orders,
    COALESCE(SUM(p.amount) FILTER (WHERE p.paid_at IS NOT NULL), 0) AS total_paid_amount,
    MIN(o.ordered_at) AS first_order_at,
    MAX(o.ordered_at) AS last_order_at
FROM silver.customers c
LEFT JOIN silver.orders o ON o.customer_id = c.customer_id
LEFT JOIN silver.payments p ON p.order_id = o.order_id
GROUP BY c.customer_id, c.first_name, c.last_name, c.segment, c.state
ORDER BY total_orders DESC, total_paid_amount DESC
LIMIT 20;

-- 3. Unpaid and cancelled orders audit
SELECT
    o.order_id,
    o.batch_date,
    o.status,
    o.ordered_at,
    c.email AS customer_email,
    p.method AS payment_method,
    p.amount AS payment_amount,
    p.paid_at,
    CASE
        WHEN o.status = 'Cancelled' THEN 'cancelled'
        WHEN p.order_id IS NULL THEN 'missing_payment'
        WHEN p.paid_at IS NULL THEN 'awaiting_payment'
    END AS audit_reason
FROM silver.orders o
JOIN silver.customers c ON c.customer_id = o.customer_id
LEFT JOIN silver.payments p ON p.order_id = o.order_id
WHERE o.status = 'Cancelled'
   OR p.order_id IS NULL
   OR p.paid_at IS NULL
ORDER BY o.ordered_at DESC
LIMIT 50;

-- 4. Provider product catalog
SELECT
    prov.provider_id,
    prov.trade_name AS provider_name,
    prov.state AS provider_state,
    cat.category_name,
    pr.product_id,
    pr.sku,
    pr.product_name,
    pr.unit_cost,
    pr.catalog_price,
    ROUND(pr.catalog_price - pr.unit_cost, 2) AS catalog_margin,
    pr.is_active,
    pr.as_of_date
FROM silver.products pr
JOIN silver.providers prov ON prov.provider_id = pr.provider_id
JOIN silver.categories cat ON cat.category_id = pr.category_id
WHERE pr.is_active = TRUE
ORDER BY prov.trade_name, cat.category_name, pr.product_name;
