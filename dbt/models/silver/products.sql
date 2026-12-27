SELECT DISTINCT ON (product_id)
    product_id,
    sku,
    product_name,
    description,
    category_id,
    provider_id,
    unit_cost,
    catalog_price,
    is_active,
    batch_date AS as_of_date
FROM {{ ref('_int_product_snapshots') }}
ORDER BY product_id, batch_date DESC
