# Sales Data Pipeline

[![CI](https://github.com/sian-io/sales-data-pipeline/actions/workflows/ci.yaml/badge.svg)](https://github.com/sian-io/sales-data-pipeline/actions/workflows/ci.yaml)

End-to-end Medallion data pipeline built with **FastAPI**, **PostgreSQL 16**, **dbt-postgres**, **Apache Airflow 3**, and **Streamlit**. FastAPI serves as the sole upstream source of truth (including deterministic monthly product price/cost revisions). A thin Python EL layer lands untouched per-record JSONB into `bronze`, `dbt-postgres` transforms and tests both a strict 3NF `silver` schema and a dual-grain Kimball `gold` star schema (with deterministic SQL window-function SCD Type 2 and PII stripping), and Streamlit serves analytics strictly from `gold`.

## Dashboard

![Sales Analytics Dashboard walkthrough](docs/assets/dashboard-demo.gif)

## System Architecture

```mermaid
flowchart LR
    API["FastAPI Source (:8000)<br/>/customers, /sellers<br/>/products?date=D<br/>/orders?date=D"]
    AF["Airflow 3 DAG (:8080)<br/>ingest_bronze >> transform_silver<br/>>> transform_gold >> validate_warehouse"]
    subgraph PG["PostgreSQL 16 (pipeline_db, :5432)"]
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

## Quick Start

1. **Build and start all services**
   ```sh
   docker compose up -d --build
   ```

2. **Load 45 days of historical data (populates multi-month SCD Type 2 versions)**
   ```sh
   docker compose exec airflow python -m scripts.backfill --days 45
   ```
   Or target a specific date range:
   ```sh
   docker compose exec airflow python -m scripts.backfill --start-date 2026-02-27 --end-date 2026-03-02
   ```

3. **Run a strict single-day Airflow DAG test**
   ```sh
   docker compose exec airflow python -m scripts.run_dag_test 2026-03-01
   ```

4. **Open services**

| Service | URL / Connection | Notes |
|---|---|---|
| FastAPI Docs | `http://localhost:8000/docs` | Endpoints: `/health`, `/customers`, `/sellers`, `/products?date=YYYY-MM-DD`, `/orders?date=YYYY-MM-DD` |
| Airflow UI | `http://localhost:8080` | DAG `etl_sales_pipeline` starts paused (`is_paused_upon_creation=True`). Username: `admin`; generated password is in container logs / `simple_auth_manager_passwords.json.generated` |
| Streamlit Dashboard | `http://localhost:8501` | Gold-only executive KPIs, trends, breakdowns, and SCD2 product price history |
| PostgreSQL 16 | `localhost:5432`, DB `pipeline_db`, user `admin`, password `admin` | Schemas: `bronze` (4 JSONB tables), `silver` (8 3NF tables), `gold` (7 Kimball tables). Airflow metadata lives separately in `airflow_db` |

## dbt Docs & Quality Checks

`dbt-postgres` runs inside an isolated virtualenv at `/opt/airflow/dbt_venv`. Use writable `/tmp/dbt/*` paths to avoid bind-mount permission errors:

```sh
# Build and test Silver + Gold models
docker compose exec -T airflow /opt/airflow/dbt_venv/bin/dbt build \
  --project-dir /opt/airflow/dbt \
  --profiles-dir /opt/airflow/dbt

# Generate dbt documentation and lineage graph
docker compose exec -T airflow /opt/airflow/dbt_venv/bin/dbt docs generate \
  --project-dir /opt/airflow/dbt \
  --profiles-dir /opt/airflow/dbt \
  --target-path /tmp/dbt/target
```

Example SQL queries are provided in:
- [queries/ad_hoc_silver.sql](queries/ad_hoc_silver.sql) — operational 3NF Silver queries
- [queries/analytics_gold.sql](queries/analytics_gold.sql) — dimensional Gold star schema queries

## Architecture Decision Records (ADRs)

| ADR | Title | Status |
|---|---|---|
| [001](docs/adr/001-postgresql-medallion-and-dbt-elt.md) | PostgreSQL Medallion Architecture and dbt-postgres ELT | Accepted |
| [002](docs/adr/002-api-source-of-truth-and-3nf-silver.md) | FastAPI Sole Source of Truth, Bronze JSONB, and Strict 3NF Silver | Accepted |
| [003](docs/adr/003-kimball-dual-grain-and-deterministic-scd2.md) | Kimball Dual-Grain Star Schema, PII Stripping, and Deterministic SCD Type 2 | Accepted |

## Testing & CI

Install Python 3.11+ dependencies and run `pytest`:

```sh
pip install pytest fastapi httpx requests psycopg2-binary pandas
python -m pytest -v
```

Test suites:
- `tests/test_api.py` — deterministic FastAPI endpoints and monthly SCD2 price revisions
- `tests/test_bronze.py` — atomic Bronze JSONB loading and dbt runner invocation
- `tests/test_backfill.py` — backfill date-range orchestration and CLI behavior
- `tests/test_dashboard.py` — Gold-only query layer, empty-state handling, and KPI aggregation

### CI & Branch Protection

[`.github/workflows/ci.yaml`](.github/workflows/ci.yaml) runs on pushes and pull requests to `main`:
- **`unit-tests`**: runs `pytest` on Python 3.11.
- **`infra-integration`**: boots the full Docker stack, verifies empty-state startup, runs a multi-month backfill, executes two consecutive `run_dag_test` runs for idempotency, and asserts Gold SCD Type 2 row counts and schema names.

`main` is protected by a GitHub branch ruleset requiring pull requests, blocking force pushes, and enforcing `unit-tests`, `infra-integration`, and **GitGuardian Security Checks** before merge.
