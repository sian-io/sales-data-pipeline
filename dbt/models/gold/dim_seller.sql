SELECT
    md5('seller|' || seller_id::text) AS seller_key,
    seller_id,
    first_name || ' ' || last_name AS full_name,
    region,
    hire_date,
    is_active
FROM {{ ref('sellers') }}
