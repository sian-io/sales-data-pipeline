SELECT DISTINCT ON ((payload->>'seller_id')::integer)
    (payload->>'seller_id')::integer AS seller_id,
    (payload->>'first_name')::text AS first_name,
    (payload->>'last_name')::text AS last_name,
    (payload->>'email')::text AS email,
    (payload->>'phone')::text AS phone,
    (payload->>'hire_date')::date AS hire_date,
    (payload->>'region')::text AS region,
    (payload->>'is_active')::boolean AS is_active,
    (payload->>'created_at')::timestamp AS created_at
FROM {{ source('bronze', 'raw_sellers') }}
ORDER BY (payload->>'seller_id')::integer, batch_date DESC
