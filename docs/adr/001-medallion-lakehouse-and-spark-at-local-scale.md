## ADR 001: Medallion Delta Lakehouse on MinIO with Embedded PySpark

* **Status:** Proposed
* **Date:** 2026-12-11

### Context

The legacy pipeline used pandas inside Airflow to append directly into a single PostgreSQL `treated` schema without immutable raw storage, ACID multi-table commits, or time travel. We want a 100% open-source, locally reproducible Medallion Lakehouse that demonstrates production PySpark and Delta Lake patterns without excessive DevOps overhead.

### Alternatives Considered

1. **PostgreSQL Data Warehouse**: Simple and familiar, but lacks decoupled object storage, immutable Bronze landing, and native Delta Lake time travel.
2. **Dedicated Spark Connect / Multi-Node Standalone Cluster + Separate OLAP Engine (DuckDB)**: Mirrors multi-service production topology, but adds heavy container networking, gRPC serialization workarounds, and two query engines with different S3 URI schemes (`s3a://` vs. `s3://`).
3. **MinIO S3 + Path-Based Delta Lake + Embedded PySpark (`local[*]`) inside Airflow**: Keeps all analytical data in MinIO (`s3a://lakehouse/`) as Bronze NDJSON and Silver/Gold Delta tables, runs PySpark + Delta Lake directly in the Airflow container with pre-baked JARs, and serves analytics via Spark SQL.

### Decision

Eliminate analytical PostgreSQL completely (retaining only a minimal `postgres:16-alpine` container for Airflow 3's internal metadata database). Store Bronze, Silver, and Gold layers on **MinIO S3** using path-based **Delta Lake 3.3** tables, and run **PySpark 3.5 (`local[*]`)** embedded inside Airflow.

> **Why Spark at Local Scale?** Daily synthetic volume (1k–8k rows/day, ~100–500 KB) could easily be processed by DuckDB or Polars. PySpark is intentionally chosen here to demonstrate production lakehouse engineering patterns (explicit `StructType` schemas, Catalyst expressions, ACID `MERGE INTO`, `replaceWhere`, and compaction) that scale horizontally without rewriting pipeline logic, exercised via a bulk historical backfill script (`scripts/backfill.py`).

### Consequences

* **Positive:** Zero analytical database server to manage; identical PySpark/Delta code path in `pytest` and Airflow; full ACID `_delta_log`, `MERGE INTO`, and time travel; minimal container footprint.
* **Negative:** Mixes JVM compute inside the Airflow container and lacks a centralized catalog service. In production, the exact same PySpark modules would be submitted to EMR, Databricks, or Spark Connect, and Nessie/Unity Catalog would be introduced if multi-writer locking or cross-team governance were required.