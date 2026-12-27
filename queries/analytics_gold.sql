-- Dimensional analytics queries against the Gold star schema and mart layer.

-- 1. Daily revenue and margin trend
SELECT
    m.batch_date,
    d.day_name,
    d.is_weekend,
    m.total_orders,
    m.valid_orders,
    m.cancelled_orders,
    m.returned_orders,
    m.cancellation_rate_pct,
    m.net_revenue,
    m.net_cost,
    m.net_gross_profit,
    m.gross_margin_pct,
    m.avg_order_value
FROM gold.mart_daily_sales m
JOIN gold.dim_date d ON d.date_key = m.date_key
ORDER BY m.batch_date;

-- 2. Category performance (valid orders only)
SELECT
    p.category_name,
    COUNT(DISTINCT f.order_id) AS valid_orders,
    SUM(f.quantity) AS units_sold,
    ROUND(SUM(f.line_revenue), 2) AS net_revenue,
    ROUND(SUM(f.line_cost), 2) AS total_cost,
    ROUND(SUM(f.line_profit), 2) AS gross_profit,
    ROUND(
        CASE WHEN SUM(f.line_revenue) > 0
             THEN (SUM(f.line_profit) / SUM(f.line_revenue)) * 100
             ELSE 0
        END,
        2
    ) AS gross_margin_pct
FROM gold.fact_order_items f
JOIN gold.dim_product p ON p.product_key = f.product_key
WHERE NOT f.is_cancelled
  AND NOT f.is_returned
GROUP BY p.category_name
ORDER BY net_revenue DESC;

-- 3. Seller region leaderboard (valid orders only)
SELECT
    s.region,
    COUNT(DISTINCT s.seller_id) AS active_sellers,
    COUNT(DISTINCT f.order_id) AS valid_orders,
    ROUND(SUM(f.total_amount), 2) AS net_revenue,
    ROUND(SUM(f.gross_profit), 2) AS gross_profit,
    ROUND(AVG(f.total_amount), 2) AS avg_order_value
FROM gold.fact_orders f
JOIN gold.dim_seller s ON s.seller_key = f.seller_key
WHERE NOT f.is_cancelled
  AND NOT f.is_returned
GROUP BY s.region
ORDER BY net_revenue DESC;

-- 4. SCD Type 2 product price-change margin impact
WITH multi_version_products AS (
    SELECT product_id
    FROM gold.dim_product
    GROUP BY product_id
    HAVING COUNT(*) > 1
)
SELECT
    p.product_id,
    p.sku,
    p.product_name,
    p.effective_from,
    p.effective_to,
    p.is_current,
    p.unit_cost AS version_unit_cost,
    p.catalog_price AS version_catalog_price,
    COALESCE(SUM(f.quantity), 0) AS units_sold,
    ROUND(COALESCE(SUM(f.line_revenue), 0), 2) AS revenue,
    ROUND(COALESCE(SUM(f.line_profit), 0), 2) AS gross_profit,
    ROUND(
        CASE WHEN COALESCE(SUM(f.line_revenue), 0) > 0
             THEN (SUM(f.line_profit) / SUM(f.line_revenue)) * 100
             ELSE 0
        END,
        2
    ) AS gross_margin_pct
FROM gold.dim_product p
JOIN multi_version_products mv ON mv.product_id = p.product_id
LEFT JOIN gold.fact_order_items f
       ON f.product_key = p.product_key
      AND NOT f.is_cancelled
      AND NOT f.is_returned
GROUP BY
    p.product_id,
    p.sku,
    p.product_name,
    p.effective_from,
    p.effective_to,
    p.is_current,
    p.unit_cost,
    p.catalog_price
ORDER BY p.product_id, p.effective_from;
