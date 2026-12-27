{{ config(materialized='ephemeral') }}

SELECT
    batch_date::date AS batch_date,
    (payload->>'product_id')::integer AS product_id,
    (payload->>'sku')::text AS sku,
    (payload->>'name')::text AS product_name,
    (payload->>'description')::text AS description,
    (payload->'category'->>'category_id')::smallint AS category_id,
    (payload->'category'->>'name')::text AS category_name,
    (payload->'provider'->>'provider_id')::smallint AS provider_id,
    (payload->'provider'->>'tax_id')::text AS provider_tax_id,
    (payload->'provider'->>'legal_name')::text AS provider_legal_name,
    (payload->'provider'->>'trade_name')::text AS provider_trade_name,
    (payload->'provider'->>'contact_name')::text AS provider_contact_name,
    (payload->'provider'->>'email')::text AS provider_email,
    (payload->'provider'->>'phone')::text AS provider_phone,
    (payload->'provider'->>'city')::text AS provider_city,
    (payload->'provider'->>'state')::text AS provider_state,
    (payload->'provider'->>'country')::text AS provider_country,
    (payload->'provider'->>'created_at')::timestamp AS provider_created_at,
    (payload->>'cost')::numeric(10, 2) AS unit_cost,
    (payload->>'price')::numeric(10, 2) AS catalog_price,
    (payload->>'is_active')::boolean AS is_active
FROM {{ source('bronze', 'raw_products') }}
