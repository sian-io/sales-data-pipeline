WITH ages AS (
    SELECT
        customer_id,
        first_name || ' ' || last_name AS full_name,
        segment,
        city,
        state,
        country,
        EXTRACT(
            YEAR FROM AGE(
                {% if var('as_of_date', none) %}
                    DATE '{{ var("as_of_date") }}'
                {% else %}
                    CURRENT_DATE
                {% endif %},
                birth_date
            )
        )::integer AS age_years,
        created_at
    FROM {{ ref('customers') }}
)
SELECT
    md5('customer|' || customer_id::text) AS customer_key,
    customer_id,
    full_name,
    segment,
    city,
    state,
    country,
    CASE
        WHEN age_years <= 25 THEN '18-25'
        WHEN age_years <= 35 THEN '26-35'
        WHEN age_years <= 45 THEN '36-45'
        WHEN age_years <= 55 THEN '46-55'
        ELSE '56+'
    END AS age_group,
    created_at
FROM ages
