# Implementation Plan: Open-Source Medallion Lakehouse & Dimensional E-Commerce Model (Airflow + PySpark + Delta Lake + MinIO)

## 1. Starting Point & End Goal

**Current state (`feat/dimensional-model`):**
- `db_init/init.sql` creates a single `treated` schema inside PostgreSQL with 5 seeded master tables (`categories`, `providers`, `customers`, `sellers`, `products`), 3 transactional tables (`orders`, `order_items`, `payments`), and `treated.vw_sales_flat`.
- `api/main.py` (`v2.0.0`) serves nested multi-item orders for yesterday (`GET /data`).
- `pipeline/tasks.py` extracts JSON to `/tmp`, flattens with pandas, drops `Cancelled` orders, and appends sequentially to PostgreSQL without atomic transactions.
- `airflow/dags/etl_dag.py` runs `extract_data >> transform_data >> load_data` daily using legacy `PythonOperator`.

**Target end state:**
1. **Pure Open-Source Medallion Lakehouse on MinIO S3 (`s3a://lakehouse/`)** — eliminating analytical PostgreSQL (`db_init/init.sql`):
   - **`bronze` (`s3a://lakehouse/bronze/`)**: immutable, date-partitioned raw gzipped NDJSON landing zone for daily orders (`orders/dt=YYYY-MM-DD/orders.jsonl.gz`) and product catalog snapshots (`catalog/products/dt=YYYY-MM-DD/products.jsonl.gz`).
   - **`silver` (`s3a://lakehouse/silver/`)**: ACID Delta Lake tables (`_delta_log`) with explicit `StructType` schemas, `CHECK` constraints, static master tables (`categories`, `providers`, `customers`, `sellers`), dynamic `products`, and transactional tables (`orders`, `order_items`, `payments`).
   - **`gold` (`s3a://lakehouse/gold/`)**: ACID Delta Lake Kimball Star Schema (conformed dimensions including **SCD Type 2** on `dim_product`, dual-grain facts `fact_orders` and `fact_order_items`) plus one aggregated daily mart (`rpt_daily_sales`).
2. **Embedded PySpark + Delta Lake inside Airflow (`local[*]`)**:
   - Single `airflow` container running Airflow 3 TaskFlow (`@dag` / `@task`) with OpenJDK 17, PySpark 3.5, Delta Lake 3.3, and Hadoop-AWS S3A JARs pre-installed.
   - Same PySpark + Delta code path runs identically in `pytest` and Airflow with zero gRPC serialization quirks.
   - Lightweight `postgres:16-alpine` container dedicated exclusively to Airflow's internal metadata database.
3. **Bulk Historical Backfill & Spark SQL Analytics**:
   - A dedicated backfill script (`scripts/backfill.py`) to generate and process 90–365 days of historical orders, giving Spark a meaningful workload for testing schemas, Delta `MERGE INTO`, and `OPTIMIZE` compaction.
   - Showcase analytical queries (`queries/analytics.sql`) executed directly via Spark SQL against Gold Delta tables.

> **Why Spark at Local Scale?** Daily synthetic volume (1k–8k rows/day, ~100–500 KB) could easily be processed by DuckDB or Polars. PySpark + Delta Lake is intentionally chosen here to demonstrate production-grade lakehouse engineering patterns (explicit schemas, Catalyst expressions, ACID `MERGE INTO`, `replaceWhere`, and table compaction) that scale horizontally without rewriting pipeline logic, exercised via the bulk historical backfill script.

---

## 2. Target Architecture

```text
FastAPI (/data?date=YYYY-MM-DD, /catalog/products?date=YYYY-MM-DD)
        │
        ▼
┌──────────────────────────────────────────────────────────────────────┐
│  Airflow 3 Container (TaskFlow DAG + Embedded PySpark local[*])      │
│   • ingest_bronze >> load_silver >> load_gold >> validate_gold       │
│   • PySpark 3.5 + Delta Lake 3.3 + Hadoop S3A (pre-baked JARs)       │
│   • Explicit StructType schemas, SQL MERGE INTO, replaceWhere        │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │  s3a://lakehouse/
                                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│  MinIO S3 Object Storage (s3a://lakehouse/) — Unified Storage Plane  │
│                                                                      │
│  [bronze]  orders/dt=YYYY-MM-DD/orders.jsonl.gz                      │
│            catalog/products/dt=YYYY-MM-DD/products.jsonl.gz          │
│                                                                      │
│  [silver]  Delta Tables (unpartitioned, ACID _delta_log)             │
│            • Masters: categories, providers, customers,              │
│                       sellers (seeded once), products (MERGE INTO)   │
│            • Transactional: orders, order_items, payments            │
│                                                                      │
│  [gold]    Delta Tables (Kimball Star Schema + 1 Daily Mart)         │
│            • Dims:  dim_date, dim_customer (SCD1),                   │
│                     dim_product (SCD2), dim_seller (SCD1)            │
│            • Facts: fact_orders, fact_order_items                    │
│            • Mart:  rpt_daily_sales                                  │
└──────────────────────────────────┬───────────────────────────────────┘
                                   │
                                   ▼
                 Spark SQL Analytics (`queries/analytics.sql`)
                 On-Demand Maintenance (`python -m pipeline.maintenance`)

[Airflow Metadata DB: postgres:16-alpine] ── internal Airflow state only
```

### 2.1 Bronze Layer (`s3a://lakehouse/bronze/`)
- **`orders/dt=<batch_date>/orders.jsonl.gz`**: exact raw JSON payloads from `GET /data?date=<batch_date>` (including `Cancelled` orders).
- **`catalog/products/dt=<batch_date>/products.jsonl.gz`**: daily product catalog snapshot from `GET /catalog/products?date=<batch_date>`, enabling end-to-end SCD Type 2 price/cost tracking.
- **Idempotency**: `ingest_bronze` overwrites the `dt=<batch_date>/` keys atomically via `boto3`.
- **Bucket initialization**: lightweight one-shot `minio-init` service creates the `lakehouse` bucket on `docker compose up`.

### 2.2 Silver Layer (`s3a://lakehouse/silver/` — Delta Lake)
- **Unpartitioned Layout + Non-Partition `replaceWhere`**: Because daily volume is <1 MB/day, physically partitioning by `batch_date` creates an uncompactable small-files anti-pattern. Silver transactional tables remain unpartitioned and use Delta 3.x non-partition `replaceWhere` (`batch_date = '<batch_date>'`) for atomic day-level idempotency.
- **Static Master Tables**: `categories`, `providers`, `customers`, `sellers` are seeded once idempotently if missing.
- **Dynamic Master Table**: `silver/products` is upserted daily from Bronze product snapshots via Delta `MERGE INTO`.
- **Transactional Tables** (from `bronze/orders/dt=<batch_date>/`):
  - `silver/orders`: includes `batch_date DATE NOT NULL`, enforces Delta `CHECK` constraint `delivered_at IS NULL OR (shipped_at IS NOT NULL AND delivered_at >= shipped_at)`, recomputes `total_amount = SUM(quantity * unit_price) + shipping_fee`, and **retains `Cancelled` orders** (Gold separates gross vs. net metrics).
  - `silver/order_items`: includes `batch_date DATE NOT NULL`, deterministic 1-based `line_number` via `posexplode`, and explicit `revenue = CAST(quantity * unit_price AS DECIMAL(12, 2))`.
  - `silver/payments`: includes `batch_date DATE NOT NULL` and payment status/installment fields.

### 2.3 Gold Layer (`s3a://lakehouse/gold/` — Delta Lake)

Surrogate keys are **deterministic hashes** (`xxhash64`) so retries and backfills never corrupt joins:
- SCD Type 1 (`dim_customer`, `dim_seller`): `xxhash64(natural_id)` (`BIGINT`).
- SCD Type 2 (`dim_product`): `xxhash64(product_id, CAST(effective_from AS STRING))` (`BIGINT`).

- **Conformed Dimensions:**
  1. **`gold/dim_date`** (seeded once for `2020-01-01`..`2030-12-31`): `date_key` (`YYYYMMDD`), `full_date`, `year`, `quarter`, `month`, `month_name`, `week_of_year`, `day_of_week`, `day_name`, `is_weekend`.
  2. **`gold/dim_customer`** (**SCD Type 1**, PII stripped — no `tax_id`, `email`, `phone`, `birth_date`): `customer_key`, `customer_id`, `full_name`, `segment`, `city`, `state`, `country`, `age_group` (computed against injectable `as_of_date` defaulting to `CURRENT_DATE`), `created_at`.
  3. **`gold/dim_seller`** (**SCD Type 1**): `seller_key`, `seller_id`, `full_name`, `region`, `hire_date`, `is_active`.
  4. **`gold/dim_product`** (**SCD Type 2** via Delta `MERGE INTO` tracking `product_name`, `category_name`, `provider_name`, `unit_cost`, `catalog_price`, `is_active` via SHA-256 `row_hash`):
     - Uses half-open intervals `[effective_from, effective_to)` with `9999-12-31` for active rows and `is_current BOOLEAN`.
     - **Out-of-order backfill protection**: initial product records are seeded with `effective_from = DATE '1900-01-01'` so historical backfills prior to the first run always resolve to a valid product version.
     - **Same-day re-run idempotency**: if `target.is_current = TRUE AND target.row_hash <> source.row_hash AND target.effective_from = DATE '<batch_date>'`, update attributes in place instead of creating a zero-day expired row.

- **Dual-Grain Fact Tables** (written atomically via `replaceWhere` on `batch_date = '<batch_date>'`):
  1. **`gold/fact_orders`** (1 row per order; prevents `shipping_fee` fan-out double counting): `order_id`, `batch_date`, `order_date_key`, `shipped_date_key`, `delivered_date_key`, `customer_key`, `seller_key`, `order_status`, `customer_age_group_at_order`, `is_cancelled`, `is_returned`, `payment_method`, `payment_installments`, `is_paid`, `item_count`, `total_units`, `gross_items_amount`, `shipping_fee`, `total_amount`, `total_cost`, `gross_profit`, `hours_to_ship`, `hours_to_deliver`.
  2. **`gold/fact_order_items`** (1 row per `(order_id, line_number)`): joins `silver/order_items` to `gold/dim_product` via point-in-time range (`oi.batch_date >= p.effective_from AND oi.batch_date < p.effective_to`), capturing `product_key`, `quantity`, `catalog_unit_price`, `unit_price`, `unit_cost`, `discount_amount`, `line_revenue`, `line_cost`, `line_profit`.

- **Aggregated Data Mart:**
  - **`gold/rpt_daily_sales`** (grain: `batch_date`, refreshed via `replaceWhere`): `total_orders`, `valid_orders`, `cancelled_orders`, `returned_orders`, `cancellation_rate_pct`, `return_rate_pct`, `unique_customers`, `total_units`, `gross_revenue`, `net_revenue`, `shipping_revenue`, `total_cost`, `net_gross_profit`, `gross_margin_pct`, `avg_order_value`, `avg_hours_to_ship`, `avg_hours_to_deliver`.
  - Category performance, seller regional performance, and customer LTV are served directly via Spark SQL queries in `queries/analytics.sql` over the Gold Star Schema.

### 2.4 Data Quality & Maintenance
- **`validate_gold` task**: runs PySpark assertions after `load_gold`—row-count parity against Bronze, PK uniqueness on Silver/Gold tables, `CAST(ordered_at AS DATE) == batch_date`, `LEFT ANTI JOIN` FK referential integrity, SCD2 single-current-row & non-overlapping interval invariants, and cent-exact financial reconciliation between `silver/orders`, `gold/fact_orders`, `gold/fact_order_items`, and `gold/rpt_daily_sales`. Logs a clear pass/fail summary to Airflow logs and raises `ValueError` on any failure.
- **On-demand Maintenance (`pipeline/maintenance.py`)**: CLI command (`python -m pipeline.maintenance`) running plain `OPTIMIZE` and `VACUUM ... RETAIN 168 HOURS` across Silver and Gold Delta tables so reviewers can trigger and observe compaction on demand.

### 2.5 Orchestration (`airflow/dags/etl_dag.py`)
Single linear TaskFlow DAG (`etl_sales_pipeline`, `schedule="@daily"`, `max_active_runs=1`, `retries=2`):
```text
ingest_bronze >> load_silver >> load_gold >> validate_gold
```

---

## 3. Target Folder Structure

```text
sales-data-pipeline/
├── airflow/
│   ├── Dockerfile              # Airflow 3 + OpenJDK 17 + PySpark + Delta + S3A JARs
│   ├── requirements.txt
│   └── dags/
│       └── etl_dag.py          # Linear 4-task TaskFlow DAG
├── api/
│   ├── Dockerfile
│   ├── main.py                 # GET /data?date=... & GET /catalog/products?date=...
│   └── requirements.txt
├── pipeline/
│   ├── __init__.py
│   ├── config.py               # MinIO S3 & LAKEHOUSE_ROOT config (env/Airflow fallback)
│   ├── spark.py                # Shared SparkSession builder (Delta + S3A) & helpers
│   ├── bronze.py               # ingest_bronze (requests + boto3)
│   ├── silver.py               # Explicit schemas, posexplode, Delta replaceWhere
│   ├── gold.py                 # Dimensions (SCD1/SCD2), dual-grain facts, rpt_daily_sales
│   ├── quality.py              # PySpark DQ assertions & reconciliation
│   └── maintenance.py          # On-demand CLI for Delta OPTIMIZE & VACUUM
├── scripts/
│   └── backfill.py             # Bulk historical backfill (90–365 days)
├── queries/
│   └── analytics.sql           # Showcase Spark SQL queries (daily, category, seller, LTV)
├── tests/
│   ├── test_api.py
│   └── test_spark_transforms.py
├── docs/
│   └── adr/                    # 3 crisp ADRs finalized after CI passes
├── docker-compose.yaml         # api, minio, minio-init, postgres (Airflow only), airflow
└── README.md
```

---

## 4. Phased Implementation Plan

### Phase 1 — API Date Parameterization & Product Catalog Endpoint
- **`api/main.py`**:
  - Add optional `date: dt.date | None = Query(default=None)` to `GET /data` (defaults to yesterday).
  - Add `GET /catalog/products?date=YYYY-MM-DD` with a deterministic price/cost adjustment rule on specific dates so SCD Type 2 drift can be tested end-to-end.
  - Remove unused constant `NUM_PROVIDERS`.
- **`tests/test_api.py`**:
  - Verify `GET /data?date=2026-08-21&limit=5` emits matching `date` and `order_id` prefix, invalid dates return `422`, and `GET /catalog/products` returns deterministic schemas and price changes.

### Phase 2 — Docker Infrastructure (`airflow/`, `docker-compose.yaml`)
- **Delete `db_init/init.sql` and `db_init/` directory**.
- **`airflow/Dockerfile`**:
  - Base on `apache/airflow:3.0.x-python3.12`, install OpenJDK 17 (`openjdk-17-jre-headless`), and install `pyspark>=3.5.0,<4.0.0`, `delta-spark>=3.3.0,<3.4.0`, `boto3`, and `requests`.
  - Pre-download `delta-spark` and `hadoop-aws` JARs during image build so DAG runs require zero runtime Maven downloads.
- **`docker-compose.yaml`**:
  - Services: `api`, `minio`, `minio-init` (`mc mb --ignore-existing local/lakehouse`), `postgres:16-alpine` (Airflow metadata only), and `airflow` (with MinIO credentials and `LAKEHOUSE_ROOT=s3a://lakehouse` injected via env vars).

### Phase 3 — Medallion PySpark Pipeline & Backfill (`pipeline/`, `scripts/`)
- Delete legacy `pipeline/tasks.py` and implement `config.py`, `spark.py`, `bronze.py`, `silver.py`, `gold.py`, `quality.py`, and `maintenance.py`.
- All Spark functions accept an injected `spark: SparkSession` parameter so `pytest` can reuse a session-scoped local Spark fixture.
- Implement **`scripts/backfill.py`** to ingest and process a configurable date range (e.g., `--days 180`), demonstrating Spark execution stages, Delta compaction, and SCD2 history at meaningful scale.

### Phase 4 — Airflow 3 TaskFlow DAG & Analytics SQL (`airflow/dags/`, `queries/`)
- Rewrite **`airflow/dags/etl_dag.py`** as a clean 4-task TaskFlow DAG: `ingest_bronze >> load_silver >> load_gold >> validate_gold`.
- Write **`queries/analytics.sql`** with executive Spark SQL queries (daily net revenue & margin trend, SCD2 historical product price/cost impact, category & seller regional performance, and customer LTV ranking).

### Phase 5 — Tests, CI & Portfolio Documentation
- **`tests/test_spark_transforms.py`** (replaces `tests/test_etl.py`):
  - Session-scoped local `SparkSession` writing to `tmp_path`.
  - Unit tests for `bronze.py` (mocked HTTP + `boto3`), `silver.py` (`posexplode` `line_number`, `Cancelled` retention, `CHECK` constraint), `gold.py` (deterministic `xxhash64` keys, SCD2 initial `1900-01-01` floor, price-change expiration, same-day in-place update, point-in-time range joins, `as_of_date` determinism), and `quality.py` (verifying both passing and failing assertions).
- **`.github/workflows/ci.yaml`**:
  - `unit-tests`: Java 17 + `pytest` running API and PySpark/Delta tests.
  - `integration`: boot Docker Compose stack, run `airflow dags test etl_sales_pipeline 2026-01-15` twice to prove end-to-end idempotency, and tear down cleanly.
- **Portfolio Docs (`docs/adr/`, `README.md`)**:
  - Once CI passes, consolidate `docs/adr/` into **3 crisp, Accepted ADRs**:
    1. `001-medallion-lakehouse-and-spark-at-local-scale.md`
    2. `002-dual-grain-star-schema-and-scd2.md`
    3. `003-idempotency-unpartitioned-delta-and-dq.md`
  - Remove `docs/AGENTS.md` and `docs/PLAN.md` from `main` before publishing the portfolio.
  - Update `README.md` with a Mermaid architecture diagram, Gold star-schema ERD, quickstart & backfill commands, and screenshots of the Airflow DAG and Spark UI.

---

## 5. Verification Checklist

1. **Unit tests**: `python -m pytest -v` passes all API and PySpark/Delta transformation tests locally with zero skipped tests.
2. **Fresh Docker boot**: `docker compose down -v && docker compose up -d --build` creates the `lakehouse` bucket in MinIO (`:9001`), boots Airflow (`:8080`) with Postgres metadata only, and serves FastAPI (`:8000`).
3. **End-to-end idempotency**: Running `docker exec airflow airflow dags test etl_sales_pipeline 2026-01-15` twice succeeds both times with zero duplicate keys, zero-day SCD2 protection, and passing `validate_gold` reconciliation.
4. **Bulk backfill & maintenance**: Running `scripts/backfill.py --days 90` followed by `python -m pipeline.maintenance` populates multi-month Delta tables, triggers SCD2 product versions, and compacts files cleanly.

---

## 6. Intentionally Skipped Scope (Production Upgrade Paths)

- **Dedicated Spark Cluster / Spark Connect / EMR**: Embedded `local[*]` keeps the portfolio simple and debuggable; production would submit the exact same PySpark modules to Spark Connect, EMR, or Databricks.
- **External Catalog (Hive Metastore / Nessie / Unity Catalog)**: Path-based Delta tables avoid an extra container while preserving full ACID `_delta_log` and time travel; add Nessie or Unity Catalog if multi-writer locking or cross-team governance is needed.
- **Separate OLAP Engine (DuckDB / Trino)**: Spark SQL queries Gold Delta tables directly without managing a second engine or S3 URI scheme.