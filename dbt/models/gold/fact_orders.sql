WITH order_items_agg AS (
    SELECT
        order_id,
        COUNT(*)::integer AS item_count,
        SUM(quantity)::integer AS total_units,
        SUM(line_revenue)::numeric(12, 2) AS gross_items_amount,
        SUM(line_cost)::numeric(12, 2) AS total_cost,
        SUM(line_profit)::numeric(12, 2) AS gross_profit
    FROM {{ ref('fact_order_items') }}
    GROUP BY order_id
)
SELECT
    o.order_id,
    o.batch_date,
    TO_CHAR(o.ordered_at::date, 'YYYYMMDD')::integer AS order_date_key,
    CASE
        WHEN o.shipped_at IS NOT NULL THEN TO_CHAR(o.shipped_at::date, 'YYYYMMDD')::integer
    END AS shipped_date_key,
    CASE
        WHEN o.delivered_at IS NOT NULL THEN TO_CHAR(o.delivered_at::date, 'YYYYMMDD')::integer
    END AS delivered_date_key,
    dc.customer_key,
    ds.seller_key,
    o.status AS order_status,
    (o.status = 'Cancelled') AS is_cancelled,
    (o.status = 'Returned') AS is_returned,
    p.method AS payment_method,
    p.installments AS payment_installments,
    (p.paid_at IS NOT NULL) AS is_paid,
    agg.item_count,
    agg.total_units,
    agg.gross_items_amount,
    o.shipping_fee,
    (agg.gross_items_amount + o.shipping_fee)::numeric(12, 2) AS total_amount,
    agg.total_cost,
    (agg.gross_items_amount - agg.total_cost)::numeric(12, 2) AS gross_profit,
    CASE
        WHEN o.shipped_at IS NOT NULL
            THEN ROUND((EXTRACT(EPOCH FROM (o.shipped_at - o.ordered_at)) / 3600.0)::numeric, 2)
    END AS hours_to_ship,
    CASE
        WHEN o.delivered_at IS NOT NULL
            THEN ROUND((EXTRACT(EPOCH FROM (o.delivered_at - o.ordered_at)) / 3600.0)::numeric, 2)
    END AS hours_to_deliver
FROM {{ ref('orders') }} AS o
INNER JOIN order_items_agg AS agg
    ON agg.order_id = o.order_id
INNER JOIN {{ ref('payments') }} AS p
    ON p.order_id = o.order_id
INNER JOIN {{ ref('dim_customer') }} AS dc
    ON dc.customer_id = o.customer_id
INNER JOIN {{ ref('dim_seller') }} AS ds
    ON ds.seller_id = o.seller_id
