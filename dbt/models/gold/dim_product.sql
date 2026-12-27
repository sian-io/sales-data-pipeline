WITH hashed AS (
    SELECT
        batch_date,
        product_id,
        sku,
        product_name,
        category_name,
        provider_trade_name AS provider_name,
        unit_cost,
        catalog_price,
        is_active,
        md5(concat_ws('|',
            product_name, category_name, provider_trade_name,
            unit_cost::text, catalog_price::text, is_active::text
        )) AS row_hash
    FROM {{ ref('_int_product_snapshots') }}
),
changes AS (
    SELECT
        *,
        LAG(row_hash) OVER (PARTITION BY product_id ORDER BY batch_date) AS prev_hash
    FROM hashed
),
versions AS (
    SELECT
        *,
        ROW_NUMBER() OVER (PARTITION BY product_id ORDER BY batch_date) AS version_num,
        LEAD(batch_date) OVER (PARTITION BY product_id ORDER BY batch_date) AS next_change_date
    FROM changes
    WHERE prev_hash IS NULL OR row_hash <> prev_hash
)
SELECT
    md5('product|' || product_id::text || '|' ||
        (CASE WHEN version_num = 1 THEN DATE '1900-01-01' ELSE batch_date END)::text
    ) AS product_key,
    product_id,
    sku,
    product_name,
    category_name,
    provider_name,
    unit_cost,
    catalog_price,
    is_active,
    row_hash,
    CASE WHEN version_num = 1 THEN DATE '1900-01-01' ELSE batch_date END AS effective_from,
    COALESCE(next_change_date, DATE '9999-12-31') AS effective_to,
    (next_change_date IS NULL) AS is_current
FROM versions
