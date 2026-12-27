# Implementation Plan: PostgreSQL Medallion Schema Architecture (FastAPI + dbt-postgres + Airflow 3 + Streamlit)

## 1. Starting Point & End Goal

**Starting point (legacy state on `feat/dimensional-model`):**
- `db_init/init.sql` created a single `treated` schema inside PostgreSQL with 5 pre-seeded master tables (`categories`, `providers`, `customers`, `sellers`, `products`), 3 transactional tables (`orders`, `order_items`, `payments`), and `treated.vw_sales_flat`.
- `api/main.py` served only nested multi-item orders (`GET /data`).
- `pipeline/tasks.py` extracted JSON to `/tmp`, flattened payloads with pandas, dropped `Cancelled` orders, and appended sequentially to PostgreSQL without atomic transactions.
- `airflow/dags/etl_dag.py` ran `extract_data >> transform_data >> load_data` daily using legacy `PythonOperator`.

**Target end state:**
1. **Multi-Endpoint FastAPI Sole Source of Truth (`api/`, `:8000`)**:
   - Exposes `/health`, `/customers`, `/sellers`, `/products?date=YYYY-MM-DD`, and `/orders?date=YYYY-MM-DD&limit=N` with deterministic seeded generation and rolling monthly catalog price/cost revisions (`product_id % 3 == 0` in odd calendar months).
   - Zero pre-seeded master data in PostgreSQL (`db_init/` initializes only `airflow_db`, the `bronze`/`silver`/`gold` schemas, and 4 empty `bronze.raw_*` JSONB tables).
2. **PostgreSQL 16 Medallion Warehouse (`pipeline_db`) + Isolated Airflow Metadata (`airflow_db`)**:
   - **`bronze` schema (4 tables)**: `raw_customers`, `raw_sellers`, `raw_products`, `raw_orders` storing untouched per-record JSONB payloads keyed by `(batch_date, <entity_id>)`, loaded atomically per `batch_date` by thin Python EL (`pipeline/bronze.py`).
   - **`silver` schema (8 strict 3NF tables + 1 ephemeral parser `_int_product_snapshots`)**: `categories`, `providers`, `products`, `customers`, `sellers`, `orders`, `order_items`, `payments`, compiled and tested by `dbt-postgres` with enforced contracts (`+materialized: table`). Retains `Cancelled` orders, omits redundant derived totals, and stores `state` as `text` (validated 2 chars).
   - **`gold` schema (7-table Kimball dual-grain Star Schema)**: `dim_date`, `dim_customer` (PII stripped), `dim_seller` (PII stripped), `dim_product` (deterministic SQL window-function SCD Type 2 directly from `_int_product_snapshots`), `fact_orders`, `fact_order_items`, and `mart_daily_sales`.
3. **Orchestration, Analytics & Gold-Only BI (`airflow/`, `queries/`, `dashboard/`)**:
   - **Airflow 3.0.2 (`LocalExecutor`, `is_paused_upon_creation=True`)**: Linear TaskFlow DAG `ingest_bronze >> transform_silver >> transform_gold >> validate_warehouse` invoking `dbt-postgres` inside an isolated `/opt/airflow/dbt_venv` with writable `/tmp/dbt/target` and `/tmp/dbt/logs`.
   - **Ad-Hoc & Dimensional SQL (`queries/`)**: Showcase SQL queries for operational 3NF Silver (`queries/ad_hoc_silver.sql`) and Kimball Gold (`queries/analytics_gold.sql`).
   - **Streamlit Dashboard (`dashboard/`, `:8501`)**: Lightweight BI app querying strictly `gold.*`, with clean empty-state handling before data is loaded.

---

## 2. Target Architecture

### System Flow

```mermaid
flowchart LR
    API["FastAPI Source<br/>/customers, /sellers<br/>/products?date=D<br/>/orders?date=D"]
    AF["Airflow 3 DAG<br/>ingest_bronze >> transform_silver<br/>>> transform_gold >> validate_warehouse"]
    subgraph PG["PostgreSQL 16 (pipeline_db)"]
        BR["bronze schema<br/>raw_customers, raw_sellers<br/>raw_products, raw_orders (JSONB)"]
        SI["silver schema (3NF)<br/>categories, providers, products<br/>customers, sellers<br/>orders, order_items, payments"]
        GO["gold schema (Kimball)<br/>dim_date, dim_customer, dim_seller<br/>dim_product (SCD2)<br/>fact_orders, fact_order_items<br/>mart_daily_sales"]
    end
    AFDB[("PostgreSQL 16<br/>airflow_db (metadata)")]
    ST["Streamlit Dashboard<br/>(:8501, Gold-only)"]
    SQL["Ad-Hoc SQL Queries<br/>(queries/)"]

    API -->|"Python EL (requests + psycopg2)"| BR
    BR -->|"dbt-postgres (Silver 3NF)"| SI
    SI -->|"dbt-postgres (Gold Kimball)"| GO
    AF -.->|"orchestrates"| BR
    AF -.->|"orchestrates"| SI
    AF -.->|"orchestrates"| GO
    AF --- AFDB
    SI --> SQL
    GO --> ST
    GO --> SQL
```

### Silver Layer: 3NF Relational Model (`silver` schema)

```mermaid
erDiagram
    categories ||--o{ products : "categorizes"
    providers ||--o{ products : "supplies"
    customers ||--o{ orders : "places"
    sellers ||--o{ orders : "handles"
    orders ||--|{ order_items : "contains"
    products ||--o{ order_items : "ordered_in"
    orders ||--|| payments : "settled_by"

    categories {
        smallint category_id PK
        text category_name UK
    }
    providers {
        smallint provider_id PK
        text tax_id UK
        text legal_name
        text trade_name UK
        text contact_name
        text email
        text phone
        text city
        text state
        text country
        timestamp created_at
    }
    products {
        int product_id PK
        text sku UK
        text product_name
        text description
        smallint category_id FK
        smallint provider_id FK
        numeric unit_cost
        numeric catalog_price
        boolean is_active
        date as_of_date
    }
    customers {
        int customer_id PK
        text tax_id UK
        text first_name
        text last_name
        text email UK
        text phone
        date birth_date
        text segment
        text city
        text state
        text country
        timestamp created_at
    }
    sellers {
        int seller_id PK
        text first_name
        text last_name
        text email UK
        text phone
        date hire_date
        text region
        boolean is_active
        timestamp created_at
    }
    orders {
        bigint order_id PK
        date batch_date
        int customer_id FK
        int seller_id FK
        text status
        timestamp ordered_at
        timestamp shipped_at
        timestamp delivered_at
        numeric shipping_fee
    }
    order_items {
        bigint order_id PK,FK
        smallint line_number PK
        date batch_date
        int product_id FK
        smallint quantity
        numeric unit_price
    }
    payments {
        bigint order_id PK,FK
        date batch_date
        text method
        smallint installments
        numeric amount
        timestamp paid_at
    }
```

### Gold Layer: Kimball Dual-Grain Star Schema (`gold` schema)

```mermaid
erDiagram
    dim_date ||--o{ fact_orders : "order / shipped / delivered date"
    dim_customer ||--o{ fact_orders : "customer_key"
    dim_seller ||--o{ fact_orders : "seller_key"
    dim_date ||--o{ fact_order_items : "order_date_key"
    dim_customer ||--o{ fact_order_items : "customer_key"
    dim_seller ||--o{ fact_order_items : "seller_key"
    dim_product ||--o{ fact_order_items : "point-in-time SCD2 join"
    fact_orders ||--|{ fact_order_items : "order_id"
    dim_date ||--o{ mart_daily_sales : "date_key"

    dim_date {
        int date_key PK
        date full_date UK
        int year
        int quarter
        int month
        text month_name
        int week_of_year
        int day_of_week
        text day_name
        boolean is_weekend
    }
    dim_customer {
        text customer_key PK
        int customer_id UK
        text full_name
        text segment
        text city
        text state
        text country
        text age_group
        timestamp created_at
    }
    dim_seller {
        text seller_key PK
        int seller_id UK
        text full_name
        text region
        date hire_date
        boolean is_active
    }
    dim_product {
        text product_key PK
        int product_id
        text sku
        text product_name
        text category_name
        text provider_name
        numeric unit_cost
        numeric catalog_price
        boolean is_active
        text row_hash
        date effective_from
        date effective_to
        boolean is_current
    }
    fact_orders {
        bigint order_id PK
        date batch_date
        int order_date_key FK
        int shipped_date_key FK
        int delivered_date_key FK
        text customer_key FK
        text seller_key FK
        text order_status
        boolean is_cancelled
        boolean is_returned
        text payment_method
        smallint payment_installments
        boolean is_paid
        int item_count
        int total_units
        numeric gross_items_amount
        numeric shipping_fee
        numeric total_amount
        numeric total_cost
        numeric gross_profit
        numeric hours_to_ship
        numeric hours_to_deliver
    }
    fact_order_items {
        text order_item_key PK
        bigint order_id FK
        smallint line_number
        date batch_date
        int order_date_key FK
        text customer_key FK
        text seller_key FK
        text product_key FK
        text order_status
        boolean is_cancelled
        boolean is_returned
        smallint quantity
        numeric catalog_unit_price
        numeric unit_price
        numeric unit_cost
        numeric discount_amount
        numeric line_revenue
        numeric line_cost
        numeric line_profit
    }
    mart_daily_sales {
        date batch_date PK
        int date_key FK
        int total_orders
        int valid_orders
        int cancelled_orders
        int returned_orders
        numeric cancellation_rate_pct
        numeric return_rate_pct
        int unique_customers
        int total_units
        numeric gross_revenue
        numeric net_items_revenue
        numeric shipping_revenue
        numeric net_revenue
        numeric net_cost
        numeric net_gross_profit
        numeric gross_margin_pct
        numeric avg_order_value
        numeric avg_hours_to_ship
        numeric avg_hours_to_deliver
    }
```

---

## 3. Layer Specifications & Financial KPI Definitions

### 3.1 Bronze Layer (`bronze` schema, 4 JSONB tables)
- `bronze.raw_customers (batch_date DATE, customer_id INTEGER, payload JSONB, ingested_at TIMESTAMPTZ, PK(batch_date, customer_id))`
- `bronze.raw_sellers (batch_date DATE, seller_id INTEGER, payload JSONB, ingested_at TIMESTAMPTZ, PK(batch_date, seller_id))`
- `bronze.raw_products (batch_date DATE, product_id INTEGER, payload JSONB, ingested_at TIMESTAMPTZ, PK(batch_date, product_id))`
- `bronze.raw_orders (batch_date DATE, order_id BIGINT, payload JSONB, ingested_at TIMESTAMPTZ, PK(batch_date, order_id))`
- `pipeline/bronze.py` fetches all 4 FastAPI endpoints before opening a PostgreSQL connection, then replaces `WHERE batch_date = %s` inside a single `contextlib.closing(...)` transaction.

### 3.2 Silver Layer (`silver` schema, 8 strict 3NF tables)
- Materialized via `dbt-postgres` (`+materialized: table`, custom `generate_schema_name` macro ensuring exact `silver` schema naming) with enforced contracts (`contract: {enforced: true}`).
- **Masters (latest snapshot via `DISTINCT ON (<id>) ... ORDER BY <id>, batch_date DESC`)**: `categories`, `providers`, `products`, `customers`, `sellers`.
- **Transactional**: `orders` (retains `Cancelled` orders), `order_items` (`WITH ORDINALITY` 1-based `line_number`), `payments`.
- **Normalization & Type Guards**: No redundant derived `revenue` or `total_amount` columns in Silver; `state` stored as `text` (validated 2 chars) to avoid PostgreSQL `bpchar`/`character(1)` dbt contract pitfalls; `city`/`state`/`country` intentionally kept on `customers` and `providers`.

### 3.3 Gold Layer (`gold` schema, 7 Kimball Star Schema tables)
- Materialized via `dbt-postgres` (`+materialized: table`, exact `gold` schema naming) so out-of-order backfills always re-compute consistent SCD2 windows and fact foreign keys.
- **Deterministic Surrogate Keys**: `md5('<entity>|' || ...)` (zero external dbt packages); `dim_date.date_key` as `YYYYMMDD` integer.
- **PII Stripping**: `dim_customer` omits `tax_id`, `email`, `phone`, `birth_date` (deriving `age_group`); `dim_seller` omits `email`, `phone` (enforced via `assert_dim_customer_no_pii.sql`).
- **Deterministic SCD Type 2 (`dim_product`)**: Built via `LAG`/`LEAD` SQL window functions directly over ephemeral `_int_product_snapshots` (preserving each snapshot's historical `category_name` and `provider_trade_name`). Version 1 starts at `DATE '1900-01-01'`, intervals are half-open `[effective_from, effective_to)`, and active rows have `effective_to = DATE '9999-12-31'` and `is_current = TRUE`.
- **Dual-Grain Facts**:
  - `fact_order_items` (grain: `(order_id, line_number)`): joins `dim_product` via `oi.batch_date >= dp.effective_from AND oi.batch_date < dp.effective_to`, computing `line_revenue = ROUND((quantity * unit_price)::numeric, 2)`, `line_cost = ROUND((quantity * unit_cost)::numeric, 2)`, and `line_profit = line_revenue - line_cost`.
  - `fact_orders` (grain: `order_id`): aggregates `fact_order_items` (`gross_items_amount = SUM(line_revenue)`, `total_amount = gross_items_amount + shipping_fee`, `total_cost = SUM(line_cost)`, `gross_profit = gross_items_amount - total_cost`).
- **Daily Mart (`mart_daily_sales`) KPI Formulas**:
  - `valid_orders`: excludes both `Cancelled` and `Returned`.
  - `gross_revenue = SUM(total_amount)` (all orders, matching `silver.payments.amount`).
  - `net_items_revenue = SUM(gross_items_amount)` (valid orders).
  - `shipping_revenue = SUM(shipping_fee)` (valid orders).
  - `net_revenue = net_items_revenue + shipping_revenue`.
  - `net_cost = SUM(total_cost)` (valid orders).
  - `net_gross_profit = SUM(gross_profit)` (valid orders, `== net_items_revenue - net_cost`).
  - `gross_margin_pct = ROUND((net_gross_profit / NULLIF(net_items_revenue, 0)) * 100, 2)`.
  - `avg_order_value = ROUND(net_revenue / NULLIF(valid_orders, 0), 2)`.
  - `cancellation_rate_pct = ROUND((cancelled_orders::numeric / NULLIF(total_orders, 0)) * 100, 2)`.
  - `return_rate_pct = ROUND((returned_orders::numeric / NULLIF(total_orders - cancelled_orders, 0)) * 100, 2)`.

---

## 4. Target Folder Structure

```text
sales-data-pipeline/
├── airflow/
│   ├── Dockerfile                  # Airflow 3.0.2 + isolated /opt/airflow/dbt_venv
│   ├── requirements.txt            # psycopg2-binary, requests
│   └── dags/
│       └── etl_dag.py              # TaskFlow DAG (is_paused_upon_creation=True)
├── api/
│   ├── __init__.py
│   ├── Dockerfile                  # Package layout (/app/api/)
│   ├── catalog.py                  # Master entities & monthly SCD2 catalog revisions
│   ├── main.py                     # FastAPI v3.0.0 (/health, /customers, /sellers, /products, /orders)
│   └── requirements.txt
├── dashboard/
│   ├── __init__.py
│   ├── Dockerfile                  # Streamlit container (:8501)
│   ├── requirements.txt
│   ├── queries.py                  # Gold-only raw-cursor queries & KPI aggregation
│   └── app.py                      # Streamlit executive & SCD2 dashboard
├── db_init/
│   ├── 01-init-databases.sql       # Creates airflow_db
│   └── 02-init-bronze.sql          # Creates bronze/silver/gold schemas + 4 empty bronze.raw_* tables
├── dbt/
│   ├── dbt_project.yml
│   ├── profiles.yml
│   ├── macros/
│   │   └── generate_schema_name.sql
│   ├── models/
│   │   ├── bronze/sources.yml
│   │   ├── silver/                 # _int_product_snapshots + 8 3NF models + schema.yml
│   │   └── gold/                   # 4 dims + 2 facts + mart_daily_sales + schema.yml
│   └── tests/                      # Singular Silver parity, SCD2, reconciliation & PII tests
├── docs/
│   ├── AGENTS.md
│   ├── PLAN.md
│   └── adr/                        # 3 ADRs (Proposed -> Accepted after Task 9 CI verification)
├── pipeline/
│   ├── __init__.py
│   ├── config.py                   # PipelineConfig dataclass
│   ├── bronze.py                   # Atomic FastAPI -> PostgreSQL JSONB EL
│   └── dbt_runner.py               # Subprocess dbt wrapper (/tmp/dbt/{target,logs})
├── queries/
│   ├── ad_hoc_silver.sql           # Operational 3NF Silver showcase queries
│   └── analytics_gold.sql          # Dimensional Gold showcase queries
├── scripts/
│   ├── __init__.py
│   ├── backfill.py                 # Historical backfill CLI (--days 45)
│   └── run_dag_test.py             # Strict Airflow 3 dag.test() runner
├── tests/
│   ├── test_api.py
│   ├── test_bronze.py
│   ├── test_backfill.py
│   └── test_dashboard.py
├── .github/workflows/ci.yaml
├── docker-compose.yaml
└── README.md
```

---

## 5. Phased Implementation Checklist

- [x] **Task 1 — Pivot Repository Documentation**: Replace legacy `docs/PLAN.md` and 3 legacy ADRs with the PostgreSQL + dbt + Airflow 3 + Streamlit plan and 3 `Proposed` ADRs (`001-postgresql-medallion-and-dbt-elt.md`, `002-api-source-of-truth-and-3nf-silver.md`, `003-kimball-dual-grain-and-deterministic-scd2.md`).
- [ ] **Task 2 — Multi-Endpoint Deterministic FastAPI**: Refactor `api/` (`v3.0.0`) with `/health`, `/customers`, `/sellers`, `/products?date=...`, and `/orders?date=...&limit=...`, monthly SCD2 price/cost revisions, and `tests/test_api.py`.
- [ ] **Task 3 — PostgreSQL Bronze Init, Isolated dbt Image & Compose Stack**: Replace `db_init/init.sql` with `01-init-databases.sql` (`airflow_db`) and `02-init-bronze.sql` (`bronze`/`silver`/`gold` schemas + 4 `bronze.raw_*` tables); configure `airflow/Dockerfile` (`/opt/airflow/dbt_venv`) and `docker-compose.yaml` (`DBT_TARGET_PATH=/tmp/dbt/target`, `DBT_LOG_PATH=/tmp/dbt/logs`).
- [ ] **Task 4 — Python Bronze EL & dbt Runner**: Replace `pipeline/tasks.py` and `tests/test_etl.py` with `pipeline/config.py`, `pipeline/bronze.py`, `pipeline/dbt_runner.py`, and `tests/test_bronze.py`.
- [ ] **Task 5 — dbt Project & Silver 3NF Models + Tests**: Implement `dbt/dbt_project.yml`, `profiles.yml`, `generate_schema_name.sql`, `sources.yml`, `_int_product_snapshots.sql`, 8 Silver 3NF models with enforced contracts, and singular Silver/Bronze parity tests.
- [ ] **Task 6 — Gold Kimball Star Schema, SCD2 & Reconciliation Tests**: Implement `dim_date`, `dim_customer`, `dim_seller`, `dim_product` (window-function SCD2), `fact_order_items`, `fact_orders`, `mart_daily_sales`, and singular SCD2/reconciliation/PII tests.
- [ ] **Task 7 — Airflow 3 DAG, Strict Test Runner, Backfill CLI & SQL Queries**: Rewrite `airflow/dags/etl_dag.py` (`is_paused_upon_creation=True`), create `scripts/backfill.py`, `scripts/run_dag_test.py`, `queries/*.sql`, and `tests/test_backfill.py`.
- [ ] **Task 8 — Gold-Only Streamlit Dashboard**: Build `dashboard/` (`:8501`) with raw-cursor queries, empty-state banner, dual-grain filters, SCD2 history view, and `tests/test_dashboard.py`.
- [ ] **Task 9 — CI Workflow, Portfolio README & ADR Acceptance**: Update `.github/workflows/ci.yaml` and `README.md`, run full clean-volume verification, and promote the 3 ADRs from `Proposed` to `Accepted`.

---

## 6. Verification Criteria

1. **Unit tests**: `python -m pytest -v` passes all API, Bronze EL, backfill, and dashboard tests locally with zero skipped tests.
2. **dbt build & schema integrity**: `/opt/airflow/dbt_venv/bin/dbt build` passes all Silver and Gold models, enforced contracts, PK/FK tests, SCD2 invariants, PII stripping, and cent-exact financial reconciliation; `information_schema.tables` contains strictly `bronze` (4), `silver` (8), and `gold` (7) tables inside `pipeline_db` (zero `public_silver` or `public_gold`).
3. **Clean-volume Docker boot & idempotency**: `docker compose down -v && docker compose up -d --build` boots healthy `postgres`, `api`, `airflow`, and `dashboard` services; a 45-day backfill populates multi-month SCD2 versions (`16` expired + `48` active rows in `gold.dim_product`); running `python -m scripts.run_dag_test <date>` twice consecutively exits `0` with `DagRunState.SUCCESS`.
4. **Gold-only BI**: Visiting `http://localhost:8501` displays the setup banner before backfill and interactive KPIs, daily trends, regional/category breakdowns, and SCD2 product history afterward.
