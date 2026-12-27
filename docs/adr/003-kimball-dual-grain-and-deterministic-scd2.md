## ADR 003: Kimball Dual-Grain Star Schema, PII Stripping, and Deterministic SCD Type 2

* **Status:** Proposed
* **Date:** 2026-12-27

### Context

E-commerce orders combine header-level attributes and measures (`shipping_fee`, `payment_method`, `payment_installments`, fulfillment timestamps) with line-item measures (`quantity`, `unit_price`, `unit_cost`, `discount_amount`). Collapsing both grains into one table causes fan-out double counting of `shipping_fee` when aggregating line items. In addition, product prices and costs change across months, requiring point-in-time historical attribution that remains deterministic across retries and out-of-order historical backfills.

### Alternatives Considered

1. **Single flattened `fact_sales` table**: Forces arbitrary `shipping_fee` allocation across line items or error-prone `DISTINCT` aggregations in downstream analytics.
2. **Wall-clock `dbt snapshot` (`CURRENT_TIMESTAMP`)**: Sets `dbt_valid_from`/`dbt_valid_to` from execution wall-clock time rather than business `batch_date`, corrupting historical backfills and out-of-order runs.
3. **Incremental Gold fact and dimension loads**: Risks leaving stale `product_key` foreign keys in previously written `fact_order_items` rows whenever an out-of-order backfill shifts version 1's `effective_from` or inserts an earlier product version.
4. **Dual-grain facts + `md5` surrogate keys + window-function SCD Type 2 (`dim_product`) + full-table Gold rebuild**: Separates order and line-item grains cleanly, strips PII from analytical dimensions, and derives deterministic SCD2 intervals directly from `_int_product_snapshots`.

### Decision

Model the `gold` schema as a **7-table Kimball Star Schema** materialized with full-table rebuilds (`+materialized: table`):

* **Conformed Dimensions (4)**:
  * `dim_date`: Calendar dimension (`date_key` as `YYYYMMDD` integer).
  * `dim_customer` (SCD Type 1): Deterministic `md5('customer|' || customer_id::text)` key; **PII stripped** (excludes `tax_id`, `email`, `phone`, `birth_date`, deriving `age_group` instead).
  * `dim_seller` (SCD Type 1): Deterministic `md5('seller|' || seller_id::text)` key; **PII stripped** (excludes `email`, `phone`).
  * `dim_product` (SCD Type 2): Built directly from the ephemeral `_int_product_snapshots` model—preserving each snapshot's historical `category_name` and `provider_trade_name` without joining latest-only Silver tables. Uses `md5` `row_hash` over `(product_name, category_name, provider_name, unit_cost, catalog_price, is_active)` with `LAG`/`LEAD` SQL window functions partitioned by `product_id` ordered by `batch_date`. Version 1 (`version_num = 1`) is anchored at `DATE '1900-01-01'`, intervals are half-open `[effective_from, effective_to)`, active rows use `effective_to = DATE '9999-12-31'` with `is_current = TRUE`, and `product_key = md5('product|' || product_id::text || '|' || effective_from::text)`.
* **Dual-Grain Fact Tables (2)**:
  * `fact_orders` (grain: 1 row per `order_id`): Aggregates item sums (`item_count`, `total_units`, `gross_items_amount`, `total_cost`, `gross_profit`) alongside order header `shipping_fee`, `total_amount`, fulfillment lead times, and payment attributes, preventing shipping fan-out.
  * `fact_order_items` (grain: 1 row per `(order_id, line_number)`): Joins `silver.order_items` to `dim_product` via point-in-time range (`oi.batch_date >= dp.effective_from AND oi.batch_date < dp.effective_to`) to record historical `catalog_unit_price`, `unit_cost`, `discount_amount`, `line_revenue`, `line_cost`, and `line_profit`.
* **Aggregated Data Mart (1)**:
  * `mart_daily_sales` (grain: `batch_date`): Pre-aggregates daily executive KPIs (`valid_orders`, `gross_revenue`, `net_items_revenue`, `shipping_revenue`, `net_revenue`, `net_cost`, `net_gross_profit`, `gross_margin_pct`, `avg_order_value`, `cancellation_rate_pct`, `return_rate_pct`) for the Gold-only Streamlit dashboard (`:8501`).

### Consequences

* **Positive:** Cent-exact financial reconciliation across `silver.payments`, `gold.fact_orders`, `gold.fact_order_items`, and `gold.mart_daily_sales`; zero shipping fan-out; PII-free Gold layer verified by `assert_dim_customer_no_pii.sql`; 100% deterministic under same-day re-runs and out-of-order historical backfills.
* **Negative:** Full-table Gold rebuilds reprocess all Bronze/Silver history on each run. At portfolio/mid-scale PostgreSQL volume this completes in seconds; if daily volume grows significantly, it can be evolved to incremental partitions with targeted lookback rebuilds.
