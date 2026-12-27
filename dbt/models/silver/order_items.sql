SELECT
    (o.payload->>'order_id')::bigint AS order_id,
    item.line_number::smallint AS line_number,
    o.batch_date::date AS batch_date,
    (item.val->>'product_id')::integer AS product_id,
    (item.val->>'quantity')::smallint AS quantity,
    (item.val->>'unit_price')::numeric(10, 2) AS unit_price
FROM {{ source('bronze', 'raw_orders') }} AS o
CROSS JOIN LATERAL jsonb_array_elements(o.payload->'items') WITH ORDINALITY AS item(val, line_number)
