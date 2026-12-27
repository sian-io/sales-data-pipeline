## ADR 002: FastAPI Sole Source of Truth, Bronze JSONB, and Strict 3NF Silver

* **Status:** Proposed
* **Date:** 2026-12-27

### Context

In the initial repository state, `db_init/init.sql` pre-seeded five master tables (`categories`, `providers`, `customers`, `sellers`, `products`) directly inside PostgreSQL while FastAPI served only daily order payloads (`GET /data`). That split source of truth prevented end-to-end catalog lifecycle tracking, precluded deterministic product price/cost drift for SCD Type 2 testing, and left the legacy `pipeline/tasks.py` script flattening order lines and dropping `Cancelled` orders in Python before loading.

### Alternatives Considered

1. **Keep pre-seeded master tables in `db_init/` and ingest only orders from FastAPI**: Leaves master entities static inside SQL init scripts and prevents the pipeline from sourcing catalog updates over HTTP.
2. **Typed relational staging columns in Bronze**: Couples Bronze ingestion to upstream JSON field layouts, causing ingestion failures whenever optional source attributes evolve.
3. **Multi-endpoint FastAPI sole source + per-record `bronze.raw_*` JSONB + strict 3NF Silver (8 tables)**: Eliminates pre-seeded master data from PostgreSQL, lands untouched per-record JSONB keyed by `(batch_date, entity_id)`, and normalizes Silver into strict Third Normal Form for ad-hoc operational SQL.

### Decision

Make the multi-endpoint FastAPI service (`GET /health`, `GET /customers`, `GET /sellers`, `GET /products?date=YYYY-MM-DD`, `GET /orders?date=YYYY-MM-DD&limit=N`) the **sole source of truth**, with zero pre-seeded master data in PostgreSQL (`db_init/` creates only `airflow_db`, the `bronze`/`silver`/`gold` schemas, and four empty `bronze.raw_*` tables).

* **Bronze Layer (`bronze.raw_*`)**: Store untouched per-record JSONB payloads in `bronze.raw_customers`, `bronze.raw_sellers`, `bronze.raw_products`, and `bronze.raw_orders`, each keyed by `(batch_date, <entity_id>)` with `ingested_at TIMESTAMPTZ`. `pipeline/bronze.py` fetches all four endpoints and executes an atomic per-`batch_date` `DELETE` + bulk `INSERT` inside a single PostgreSQL transaction.
* **Strict 3NF Silver Layer (`silver.*`, 8 tables)**: Parse Bronze JSONB via dbt (sharing an ephemeral `_int_product_snapshots` parser) into exactly eight 3NF tables: `categories`, `providers`, `products`, `customers`, `sellers`, `orders`, `order_items`, and `payments`.
  * Master tables (`categories`, `providers`, `products`, `customers`, `sellers`) deduplicate to the latest snapshot via `DISTINCT ON (<id>) ... ORDER BY <id>, batch_date DESC`, removing transitive category and provider dependencies from `products`.
  * `silver.order_items` explodes `payload->'items'` via `jsonb_array_elements(...) WITH ORDINALITY` for deterministic 1-based `line_number`.
  * **No redundant derived totals**: `silver.orders` omits derived `total_amount` and `silver.order_items` omits derived `revenue`; arithmetic consistency is verified by singular dbt tests against `silver.payments.amount`.
  * **Retain `Cancelled` orders**: `silver.orders` retains all order statuses so Bronze-to-Silver order count parity holds 1:1 (`assert_bronze_silver_order_count_parity.sql`).
  * **`text` for `state` column**: Store two-letter `state` codes as `text` (validated to length 2 in dbt tests) instead of `CHAR(2)` to avoid PostgreSQL `bpchar`/`character(1)` dbt contract mismatches.
  * **Intentional non-splitting of geography**: Keep `city`, `state`, and `country` directly on `customers` and `providers` rather than introducing a separate `locations` lookup table, avoiding over-normalization of simple postal attributes while keeping `categories` and `providers` normalized out of `products`.

### Consequences

* **Positive:** Single authoritative upstream API; deterministic replayability from raw JSONB; clean 3NF relational schema suitable for operational ad-hoc queries (`queries/ad_hoc_silver.sql`); zero update anomalies from redundant derived totals.
* **Negative:** Storing daily snapshots of master entities per `batch_date` in Bronze uses slightly more storage than delta-only capture, trading modest disk overhead for deterministic historical lookup and backfill replayability.
