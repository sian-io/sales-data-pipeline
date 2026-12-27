WITH daily_agg AS (
    SELECT
        batch_date,
        TO_CHAR(batch_date, 'YYYYMMDD')::integer AS date_key,
        COUNT(*)::integer AS total_orders,
        COUNT(*) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned'))::integer AS valid_orders,
        COUNT(*) FILTER (WHERE is_cancelled)::integer AS cancelled_orders,
        COUNT(*) FILTER (WHERE is_returned)::integer AS returned_orders,
        COUNT(DISTINCT customer_key) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned'))::integer AS unique_customers,
        COALESCE(SUM(total_units) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned')), 0)::integer AS total_units,
        SUM(total_amount)::numeric(14, 2) AS gross_revenue,
        COALESCE(SUM(gross_items_amount) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned')), 0)::numeric(14, 2) AS net_items_revenue,
        COALESCE(SUM(shipping_fee) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned')), 0)::numeric(14, 2) AS shipping_revenue,
        COALESCE(SUM(total_cost) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned')), 0)::numeric(14, 2) AS net_cost,
        COALESCE(SUM(gross_profit) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned')), 0)::numeric(14, 2) AS net_gross_profit,
        ROUND(AVG(hours_to_ship) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned'))::numeric, 2) AS avg_hours_to_ship,
        ROUND(AVG(hours_to_deliver) FILTER (WHERE order_status NOT IN ('Cancelled', 'Returned'))::numeric, 2) AS avg_hours_to_deliver
    FROM {{ ref('fact_orders') }}
    GROUP BY batch_date
)
SELECT
    batch_date,
    date_key,
    total_orders,
    valid_orders,
    cancelled_orders,
    returned_orders,
    ROUND((cancelled_orders::numeric / NULLIF(total_orders, 0)) * 100, 2) AS cancellation_rate_pct,
    ROUND((returned_orders::numeric / NULLIF(total_orders - cancelled_orders, 0)) * 100, 2) AS return_rate_pct,
    unique_customers,
    total_units,
    gross_revenue,
    net_items_revenue,
    shipping_revenue,
    (net_items_revenue + shipping_revenue)::numeric(14, 2) AS net_revenue,
    net_cost,
    net_gross_profit,
    ROUND((net_gross_profit / NULLIF(net_items_revenue, 0)) * 100, 2) AS gross_margin_pct,
    ROUND((net_items_revenue + shipping_revenue) / NULLIF(valid_orders, 0), 2) AS avg_order_value,
    avg_hours_to_ship,
    avg_hours_to_deliver
FROM daily_agg
