## ADR 002: Dual-Grain Star Schema, Deterministic Surrogate Keys, and Idempotent SCD Type 2

* **Status:** Proposed
* **Date:** 2026-12-11

### Context

E-commerce orders contain both header-level measures (`shipping_fee`, payment attributes) and line-item measures (`quantity`, `unit_price`, `unit_cost`). Flattening them into one fact table causes fan-out double counting of shipping revenue. Additionally, product prices and costs can change over time, requiring point-in-time historical accuracy during both daily runs and historical backfills.

### Alternatives Considered

1. **Single flattened `fact_sales` table**: Simpler to query, but forces awkward shipping-fee allocation or `DISTINCT` workarounds.
2. **Sequential `IDENTITY` / `monotonically_increasing_id()` surrogate keys**: Fragile across retries and backfills in Delta Lake.
3. **Dual-grain facts + `xxhash64` surrogate keys + SCD Type 2 `dim_product` with point-in-time range joins**: Cleanly separates order and line-item grains, guarantees deterministic keys, and preserves historical product attributes.

### Decision

Model the Gold layer as a Kimball Star Schema with **dual-grain facts** (`fact_orders` at order grain, `fact_order_items` at `(order_id, line_number)` grain using `posexplode`) and one aggregated daily mart (`rpt_daily_sales`), leaving category, seller, and LTV slices to Spark SQL queries. Standardize surrogate keys on deterministic hashes: `xxhash64(natural_id)` for SCD Type 1 dimensions (`dim_customer`, `dim_seller`) and `xxhash64(product_id, CAST(effective_from AS STRING))` for SCD Type 2 `dim_product`.

For `dim_product` (fed by daily `GET /catalog/products?date=<batch_date>` Bronze snapshots):
* Use half-open intervals `[effective_from, effective_to)` with `9999-12-31` for active rows.
* Seed initial product versions with `effective_from = DATE '1900-01-01'` so out-of-order historical backfills never fail FK lookups.
* Update attributes in place when `target.effective_from = DATE '<batch_date>'` to prevent zero-day expired rows on same-day retries.
* Join `fact_order_items` via point-in-time range (`batch_date >= effective_from AND batch_date < effective_to`).

### Consequences

* **Positive:** Cent-exact financial reconciliation between Silver, Gold facts, and `rpt_daily_sales`; idempotent retries and safe historical backfills; demonstrates core Kimball and SCD Type 2 patterns without over-engineering static lookup dimensions.
* **Negative:** Slightly more complex `MERGE INTO` SQL for `dim_product` and range-join logic in `fact_order_items` compared to SCD Type 1 overwrites.