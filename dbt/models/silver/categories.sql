SELECT DISTINCT ON (category_id)
    category_id,
    category_name
FROM {{ ref('_int_product_snapshots') }}
ORDER BY category_id, batch_date DESC, product_id DESC
