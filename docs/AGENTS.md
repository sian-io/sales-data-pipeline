# Repository Documents (docs)

## Architecture Decision Records (ADRs)

@./adr consolidates the initial set of Architecture Decision Records:
- `001-postgresql-medallion-and-dbt-elt.md`
- `002-api-source-of-truth-and-3nf-silver.md`
- `003-kimball-dual-grain-and-deterministic-scd2.md`

Each ADR captures a single significant architectural choice. Once marked **Accepted**, an ADR is immutable; if requirements change, a new ADR must be created to supersede it.

> **Note:** All records are marked **Proposed** until the full Docker stack and end-to-end integration tests pass in CI, at which point they should be updated to **Accepted**.

## Current implementation plan

If present, @./PLAN.md details the current coding objective and progress towards it. Whenever changes are made in the repo, this file **must** be updated to reflect the newest progress state.
