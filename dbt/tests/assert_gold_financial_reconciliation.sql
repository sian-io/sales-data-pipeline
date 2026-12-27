WITH silver_payments AS (
    SELECT
        batch_date,
        SUM(amount) AS payments_total
    FROM {{ ref('payments') }}
    GROUP BY batch_date
),
order_items_totals AS (
    SELECT
        batch_date,
        SUM(line_revenue) AS items_revenue_total,
        SUM(line_profit) AS items_profit_total
    FROM {{ ref('fact_order_items') }}
    GROUP BY batch_date
),
orders_totals AS (
    SELECT
        batch_date,
        SUM(total_amount) AS orders_total_amount,
        SUM(shipping_fee) AS orders_shipping_total,
        SUM(gross_profit) AS orders_gross_profit
    FROM {{ ref('fact_orders') }}
    GROUP BY batch_date
),
mart_totals AS (
    SELECT
        batch_date,
        gross_revenue,
        net_revenue,
        net_items_revenue,
        shipping_revenue,
        net_gross_profit,
        net_cost
    FROM {{ ref('mart_daily_sales') }}
)
SELECT
    COALESCE(sp.batch_date, oit.batch_date, ot.batch_date, mt.batch_date) AS batch_date,
    sp.payments_total,
    ot.orders_total_amount,
    oit.items_revenue_total + ot.orders_shipping_total AS items_plus_shipping,
    ot.orders_gross_profit,
    oit.items_profit_total,
    mt.gross_revenue,
    mt.net_revenue,
    mt.net_items_revenue + mt.shipping_revenue AS expected_net_revenue,
    mt.net_gross_profit,
    mt.net_items_revenue - mt.net_cost AS expected_net_gross_profit
FROM silver_payments sp
FULL OUTER JOIN order_items_totals oit ON oit.batch_date = sp.batch_date
FULL OUTER JOIN orders_totals ot ON ot.batch_date = COALESCE(sp.batch_date, oit.batch_date)
FULL OUTER JOIN mart_totals mt ON mt.batch_date = COALESCE(sp.batch_date, oit.batch_date, ot.batch_date)
WHERE ABS(COALESCE(sp.payments_total, 0) - COALESCE(ot.orders_total_amount, 0)) > 0.00
   OR ABS(COALESCE(ot.orders_total_amount, 0) - (COALESCE(oit.items_revenue_total, 0) + COALESCE(ot.orders_shipping_total, 0))) > 0.00
   OR ABS(COALESCE(ot.orders_gross_profit, 0) - COALESCE(oit.items_profit_total, 0)) > 0.00
   OR ABS(COALESCE(mt.gross_revenue, 0) - COALESCE(ot.orders_total_amount, 0)) > 0.00
   OR ABS(COALESCE(mt.net_revenue, 0) - (COALESCE(mt.net_items_revenue, 0) + COALESCE(mt.shipping_revenue, 0))) > 0.00
   OR ABS(COALESCE(mt.net_gross_profit, 0) - (COALESCE(mt.net_items_revenue, 0) - COALESCE(mt.net_cost, 0))) > 0.00
