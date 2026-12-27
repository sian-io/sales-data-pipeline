SELECT
    (payload->>'order_id')::bigint AS order_id,
    batch_date::date AS batch_date,
    (payload->'payment'->>'method')::text AS method,
    (payload->'payment'->>'installments')::smallint AS installments,
    (payload->'payment'->>'amount')::numeric(12, 2) AS amount,
    NULLIF(payload->'payment'->>'paid_at', '')::timestamp AS paid_at
FROM {{ source('bronze', 'raw_orders') }}
