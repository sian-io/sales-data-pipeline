SELECT DISTINCT ON (provider_id)
    provider_id,
    provider_tax_id AS tax_id,
    provider_legal_name AS legal_name,
    provider_trade_name AS trade_name,
    provider_contact_name AS contact_name,
    provider_email AS email,
    provider_phone AS phone,
    provider_city AS city,
    provider_state AS state,
    provider_country AS country,
    provider_created_at AS created_at
FROM {{ ref('_int_product_snapshots') }}
ORDER BY provider_id, batch_date DESC, product_id DESC
