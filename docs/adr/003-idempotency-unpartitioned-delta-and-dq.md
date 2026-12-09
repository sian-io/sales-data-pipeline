## ADR 003: Unpartitioned Delta Tables, Atomic `replaceWhere`, and Pipeline Data Quality

* **Status:** Proposed
* **Date:** 2026-12-11

### Context

Daily transactional volume is 1k–8k rows (<1 MB/day). Physically Hive-partitioning Silver and Gold Delta tables by `batch_date` creates a permanent small-files anti-pattern because Delta `OPTIMIZE` cannot compact files across partition boundaries. Furthermore, because Delta Lake does not natively enforce PK/FK constraints, data integrity must be verified explicitly in the pipeline.

### Alternatives Considered

1. **Daily `PARTITIONED BY (batch_date)` + scheduled weekly maintenance DAG**: Standard at terabyte scale, but counterproductive at <1 MB/day and unlikely to trigger organically during local portfolio reviews.
2. **Unpartitioned Delta tables + non-partition `replaceWhere` + on-demand maintenance CLI + `validate_gold` task**: Preserves atomic day-level idempotency while allowing `OPTIMIZE` to compact multiple days into right-sized Parquet files, paired with explicit PySpark DQ assertions.

### Decision

Keep Silver and Gold transactional Delta tables **unpartitioned**, using Delta 3.x non-partition `replaceWhere` (`batch_date = '<batch_date>'`) for atomic daily overwrites. Provide an on-demand CLI (`python -m pipeline.maintenance`) for running plain `OPTIMIZE` and `VACUUM RETAIN 168 HOURS` rather than a scheduled maintenance DAG.

Enforce `delivered_at IS NULL OR (shipped_at IS NOT NULL AND delivered_at >= shipped_at)` via a Silver Delta `CHECK` constraint, and run a dedicated `validate_gold` Airflow task that asserts row-count parity, PK uniqueness, `CAST(ordered_at AS DATE) == batch_date`, `LEFT ANTI JOIN` FK integrity, SCD2 single-current-row invariants, and cent-exact revenue reconciliation—failing the DAG loudly on any violation.

### Consequences

* **Positive:** Eliminates the small-files anti-pattern; keeps daily runs and bulk backfills fast and idempotent; allows reviewers to trigger and observe Delta compaction on demand; enforces strong data integrity without building a custom observability platform.
* **Negative:** `validate_gold` runs after Gold writes commit (post-write validation rather than branch-based Write-Audit-Publish). If daily volume grows by 100x+ or partial-batch quarantine is needed, supersede this ADR to introduce partitioning/Liquid Clustering and a quarantine table.