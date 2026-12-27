SELECT
    (payload->>'order_id')::bigint AS order_id,
    batch_date::date AS batch_date,
    (payload->>'customer_id')::integer AS customer_id,
    (payload->>'seller_id')::integer AS seller_id,
    (payload->>'status')::text AS status,
    (payload->>'ordered_at')::timestamp AS ordered_at,
    NULLIF(payload->>'shipped_at', '')::timestamp AS shipped_at,
    NULLIF(payload->>'delivered_at', '')::timestamp AS delivered_at,
    (payload->>'shipping_fee')::numeric(8, 2) AS shipping_fee
FROM {{ source('bronze', 'raw_orders') }}
