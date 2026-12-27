SELECT DISTINCT ON ((payload->>'customer_id')::integer)
    (payload->>'customer_id')::integer AS customer_id,
    (payload->>'tax_id')::text AS tax_id,
    (payload->>'first_name')::text AS first_name,
    (payload->>'last_name')::text AS last_name,
    (payload->>'email')::text AS email,
    (payload->>'phone')::text AS phone,
    (payload->>'birth_date')::date AS birth_date,
    (payload->>'segment')::text AS segment,
    (payload->>'city')::text AS city,
    (payload->>'state')::text AS state,
    (payload->>'country')::text AS country,
    (payload->>'created_at')::timestamp AS created_at
FROM {{ source('bronze', 'raw_customers') }}
ORDER BY (payload->>'customer_id')::integer, batch_date DESC
