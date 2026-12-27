CREATE SCHEMA IF NOT EXISTS bronze;
CREATE SCHEMA IF NOT EXISTS silver;
CREATE SCHEMA IF NOT EXISTS gold;

CREATE TABLE IF NOT EXISTS bronze.raw_customers (
    batch_date DATE NOT NULL,
    customer_id INTEGER NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (batch_date, customer_id)
);

CREATE TABLE IF NOT EXISTS bronze.raw_sellers (
    batch_date DATE NOT NULL,
    seller_id INTEGER NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (batch_date, seller_id)
);

CREATE TABLE IF NOT EXISTS bronze.raw_products (
    batch_date DATE NOT NULL,
    product_id INTEGER NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (batch_date, product_id)
);

CREATE TABLE IF NOT EXISTS bronze.raw_orders (
    batch_date DATE NOT NULL,
    order_id BIGINT NOT NULL,
    payload JSONB NOT NULL,
    ingested_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (batch_date, order_id)
);
