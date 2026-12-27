-- Ensure dbt recognizes model dependencies in the DAG.
WITH _deps AS (
    SELECT 1 FROM {{ ref('dim_customer') }} LIMIT 0
),
_deps_seller AS (
    SELECT 1 FROM {{ ref('dim_seller') }} LIMIT 0
)
SELECT
    table_schema,
    table_name,
    column_name
FROM information_schema.columns
WHERE table_schema = 'gold'
  AND table_name IN ('dim_customer', 'dim_seller')
  AND column_name IN ('tax_id', 'email', 'phone', 'birth_date')
