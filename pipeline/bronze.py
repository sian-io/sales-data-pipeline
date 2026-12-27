from contextlib import closing
from dataclasses import dataclass
import datetime as dt

import psycopg2
import psycopg2.extras
import requests

from pipeline.config import PipelineConfig


@dataclass(frozen=True)
class BronzeEntitySpec:
    """Mapping between an API endpoint and its bronze JSONB table."""

    table: str
    endpoint: str
    id_column: str
    id_field: str
    dated: bool = False


BRONZE_ENTITY_SPECS: dict[str, BronzeEntitySpec] = {
    "raw_customers": BronzeEntitySpec("raw_customers", "/customers", "customer_id", "customer_id", dated=False),
    "raw_sellers": BronzeEntitySpec("raw_sellers", "/sellers", "seller_id", "seller_id", dated=False),
    "raw_products": BronzeEntitySpec("raw_products", "/products", "product_id", "product_id", dated=True),
    "raw_orders": BronzeEntitySpec("raw_orders", "/orders", "order_id", "order_id", dated=True),
}


def _normalize_batch_date(batch_date: dt.date | str) -> dt.date:
    if isinstance(batch_date, dt.datetime):
        return batch_date.date()
    if isinstance(batch_date, dt.date):
        return batch_date
    return dt.date.fromisoformat(batch_date)


def fetch_endpoint(
    base_url: str,
    path: str,
    params: dict | None = None,
    timeout: int = 30,
) -> list[dict]:
    """Fetch a JSON array payload from the FastAPI source service."""
    url = f"{base_url.rstrip('/')}/{path.lstrip('/')}"
    response = requests.get(url, params=params, timeout=timeout)
    response.raise_for_status()
    payload = response.json()
    if not isinstance(payload, list):
        raise ValueError(f"Expected JSON array from {url}, got {type(payload).__name__}")
    return payload


def load_raw_table(
    conn,
    table: str,
    id_column: str,
    id_field: str,
    batch_date: dt.date,
    records: list[dict],
) -> int:
    """Replace a single batch_date slice in an allowlisted bronze JSONB table."""
    spec = BRONZE_ENTITY_SPECS.get(table)
    if spec is None or spec.id_column != id_column or spec.id_field != id_field:
        raise ValueError(
            f"Unsupported bronze entity specification: "
            f"table={table!r}, id_column={id_column!r}, id_field={id_field!r}"
        )
    if not records:
        raise ValueError(f"Cannot load empty records batch into bronze.{spec.table} for {batch_date}")

    parsed_date = _normalize_batch_date(batch_date)
    rows = [(parsed_date, record[spec.id_field], psycopg2.extras.Json(record)) for record in records]

    with conn.cursor() as cur:
        cur.execute(f"DELETE FROM bronze.{spec.table} WHERE batch_date = %s", (parsed_date,))
        psycopg2.extras.execute_values(
            cur,
            f"INSERT INTO bronze.{spec.table} (batch_date, {spec.id_column}, payload) VALUES %s",
            rows,
        )

    return len(rows)


def ingest_bronze(
    batch_date: dt.date | str,
    config: PipelineConfig | None = None,
) -> dict[str, int]:
    """Fetch all four source endpoints and atomically replace batch_date in bronze."""
    cfg = config or PipelineConfig.from_env()
    parsed_date = _normalize_batch_date(batch_date)
    date_params = {"date": parsed_date.isoformat()}

    # Fetch all endpoints before opening a transaction so HTTP errors never touch the DB.
    fetched: dict[str, list[dict]] = {}
    for spec in BRONZE_ENTITY_SPECS.values():
        params = date_params if spec.dated else None
        fetched[spec.table] = fetch_endpoint(cfg.api_base_url, spec.endpoint, params=params)

    counts: dict[str, int] = {}
    with closing(psycopg2.connect(cfg.warehouse_db_dsn)) as conn, conn:
        for table, spec in BRONZE_ENTITY_SPECS.items():
            counts[table] = load_raw_table(
                conn,
                spec.table,
                spec.id_column,
                spec.id_field,
                parsed_date,
                fetched[table],
            )

    return counts
