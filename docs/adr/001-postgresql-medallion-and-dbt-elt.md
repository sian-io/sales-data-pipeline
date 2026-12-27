## ADR 001: PostgreSQL Medallion Architecture and dbt-postgres ELT

* **Status:** Proposed
* **Date:** 2026-12-27

### Context

The legacy pipeline (`pipeline/tasks.py` and `db_init/init.sql`) used pandas inside Airflow to flatten API payloads and append directly into a single PostgreSQL `treated` schema without raw payload preservation, atomic multi-table loads, separation between normalized relational storage and dimensional analytics, or automated schema and reconciliation tests. We want a single-engine, locally reproducible Medallion warehouse that highlights relational 3NF modeling, Kimball dimensional modeling, deterministic SQL transformations, orchestration, and Gold-only BI visualization.

### Alternatives Considered

1. **MinIO S3 + PySpark + Delta Lake (`s3a://lakehouse/`)**: Demonstrates distributed object-store lakehouse patterns, but introduces heavy JVM/S3A infrastructure and shifts focus away from relational SQL schema architecture, 3NF normalization, and lightweight BI serving at local scale.
2. **Hybrid Physical Silver DDL (`db_init/`) + dbt Gold**: Maintains hand-written SQL `CREATE TABLE` DDL and Python DML for Silver while using dbt only for Gold, splitting transformation logic, lineage, and testing across two mechanisms.
3. **Pure SQL / Stored Procedures without dbt**: Avoids an extra tool dependency, but forfeits DAG-ordered SQL compilation, declarative schema contracts, reusable data tests, and auto-generated lineage documentation.
4. **PostgreSQL 16 (`pipeline_db`) + Thin Python EL + All-dbt ELT (`dbt-postgres`)**: Keeps PostgreSQL 16 as the sole analytical warehouse (`bronze`, `silver`, and `gold` schemas in `pipeline_db`, isolated from `airflow_db`), uses a thin Python task for atomic API-to-Bronze JSONB loading, and executes all `bronze -> silver -> gold` transformations and tests in `dbt-postgres`.

### Decision

Adopt **PostgreSQL 16 (`postgres:16-alpine`)** as the sole analytical warehouse engine, isolating warehouse data in **`pipeline_db`** (schemas `bronze`, `silver`, `gold`) from Airflow 3's internal metadata in a separate **`airflow_db`** database on the same PostgreSQL container.

* **Python EL + All-dbt ELT**: Use Python (`pipeline/bronze.py`) solely for extracting FastAPI endpoints and atomically loading raw JSONB into `bronze.raw_*`. Use **`dbt-postgres`** (`>=1.9.0,<1.11.0`) for all `bronze -> silver -> gold` transformations, schema contracts, and quality assertions.
* **Isolated Airflow + dbt Runtime**: Run Airflow 3.0.2 (`LocalExecutor`, `is_paused_upon_creation=True`) with `dbt-postgres` installed in an isolated virtualenv (**`/opt/airflow/dbt_venv`**) to avoid Python dependency conflicts with Airflow's pinned libraries. Direct dbt build artifacts and logs to container-writable paths (`DBT_TARGET_PATH=/tmp/dbt/target`, `DBT_LOG_PATH=/tmp/dbt/logs`) to prevent bind-mount `PermissionError` under Airflow UID `50000`.
* **Exact Schema Naming & Full-Table Materialization**: Materialize all `silver` and `gold` dbt models as full tables (`+materialized: table`) and override `generate_schema_name` so models write directly to `silver.*` and `gold.*` (never `public_silver` or `public_gold`).
* **Logical `dbt test` + Enforced Contracts vs. Physical PostgreSQL `FOREIGN KEY` DDL**: Because dbt full-table materializations drop/recreate target tables on each build, enforce column types and nullability on Silver via dbt `contract: {enforced: true}` and enforce PK uniqueness, FK `relationships`, `accepted_values`, and financial/SCD2 invariants via `dbt test` rather than maintaining physical `ALTER TABLE ... ADD CONSTRAINT ... FOREIGN KEY` DDL hooks.

### Consequences

* **Positive:** Single SQL warehouse engine for both operational 3NF querying and dimensional analytics; unified dbt lineage (`bronze -> silver -> gold`); zero dependency conflicts between Airflow and `dbt-postgres`; clean separation between `pipeline_db` and `airflow_db`; zero bind-mount permission issues.
* **Negative:** Full-table rebuilds reprocess loaded batches on every run and rely on post-build `dbt test` rather than database-level `FOREIGN KEY` DDL constraints during ad-hoc writes. If dataset volume grows by orders of magnitude, `silver` and `gold` models can transition to incremental/partitioned strategies with targeted lookback windows without changing upstream Bronze ingestion.
