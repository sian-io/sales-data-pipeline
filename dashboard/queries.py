from __future__ import annotations

from contextlib import closing
from dataclasses import dataclass
from typing import Any, Sequence

import pandas as pd
import psycopg2

DAILY_SALES_SQL = """
SELECT
    batch_date,
    date_key,
    total_orders,
    valid_orders,
    cancelled_orders,
    returned_orders,
    cancellation_rate_pct,
    return_rate_pct,
    unique_customers,
    total_units,
    gross_revenue,
    net_items_revenue,
    shipping_revenue,
    net_revenue,
    net_cost,
    net_gross_profit,
    gross_margin_pct,
    avg_order_value,
    avg_hours_to_ship,
    avg_hours_to_deliver
FROM gold.mart_daily_sales
ORDER BY batch_date
"""

REGIONAL_SALES_SQL = """
SELECT
    fo.batch_date,
    ds.region,
    COUNT(*) AS total_orders,
    COUNT(*) FILTER (WHERE NOT fo.is_cancelled AND NOT fo.is_returned) AS valid_orders,
    COUNT(*) FILTER (WHERE fo.is_cancelled) AS cancelled_orders,
    COUNT(*) FILTER (WHERE fo.is_returned) AS returned_orders,
    COALESCE(SUM(fo.total_amount) FILTER (WHERE NOT fo.is_cancelled AND NOT fo.is_returned), 0) AS net_revenue,
    COALESCE(SUM(fo.total_cost) FILTER (WHERE NOT fo.is_cancelled AND NOT fo.is_returned), 0) AS net_cost,
    COALESCE(SUM(fo.gross_profit) FILTER (WHERE NOT fo.is_cancelled AND NOT fo.is_returned), 0) AS net_gross_profit
FROM gold.fact_orders AS fo
JOIN gold.dim_seller AS ds
    ON fo.seller_key = ds.seller_key
GROUP BY fo.batch_date, ds.region
ORDER BY fo.batch_date, ds.region
"""

CATEGORY_SALES_SQL = """
SELECT
    foi.batch_date,
    dp.category_name,
    COALESCE(SUM(foi.quantity) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS total_units,
    COALESCE(SUM(foi.line_revenue) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_items_revenue,
    COALESCE(SUM(foi.line_cost) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_cost,
    COALESCE(SUM(foi.line_profit) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_gross_profit
FROM gold.fact_order_items AS foi
JOIN gold.dim_product AS dp
    ON foi.product_key = dp.product_key
GROUP BY foi.batch_date, dp.category_name
ORDER BY foi.batch_date, dp.category_name
"""

PRODUCT_VERSIONS_SQL = """
SELECT
    product_key,
    product_id,
    sku,
    product_name,
    category_name,
    provider_name,
    unit_cost,
    catalog_price,
    is_active,
    effective_from,
    effective_to,
    is_current
FROM gold.dim_product
ORDER BY category_name, product_name, effective_from
"""

PRODUCT_SALES_SQL = """
SELECT
    foi.batch_date,
    dp.product_key,
    dp.product_id,
    dp.sku,
    dp.product_name,
    dp.category_name,
    dp.catalog_price,
    dp.unit_cost,
    dp.effective_from,
    dp.effective_to,
    dp.is_current,
    COALESCE(SUM(foi.quantity) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS total_units,
    COALESCE(SUM(foi.line_revenue) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_items_revenue,
    COALESCE(SUM(foi.line_cost) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_cost,
    COALESCE(SUM(foi.line_profit) FILTER (WHERE NOT foi.is_cancelled AND NOT foi.is_returned), 0) AS net_gross_profit
FROM gold.fact_order_items AS foi
JOIN gold.dim_product AS dp
    ON foi.product_key = dp.product_key
GROUP BY
    foi.batch_date,
    dp.product_key,
    dp.product_id,
    dp.sku,
    dp.product_name,
    dp.category_name,
    dp.catalog_price,
    dp.unit_cost,
    dp.effective_from,
    dp.effective_to,
    dp.is_current
ORDER BY dp.category_name, dp.product_name, dp.effective_from, foi.batch_date
"""


@dataclass(frozen=True)
class DashboardData:
    daily_sales: pd.DataFrame
    regional_sales: pd.DataFrame
    category_sales: pd.DataFrame
    product_versions: pd.DataFrame
    product_sales: pd.DataFrame


def _query_df(
    conn: Any,
    sql: str,
    params: Sequence[Any] | None = None,
) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        rows = cur.fetchall()
        columns = [desc[0] for desc in (cur.description or [])]
    return pd.DataFrame(rows, columns=columns)


def fetch_dashboard_frames(dsn: str) -> DashboardData | None:
    try:
        with closing(psycopg2.connect(dsn)) as conn:
            daily_sales = _query_df(conn, DAILY_SALES_SQL)
            if daily_sales.empty:
                return None

            regional_sales = _query_df(conn, REGIONAL_SALES_SQL)
            category_sales = _query_df(conn, CATEGORY_SALES_SQL)
            product_versions = _query_df(conn, PRODUCT_VERSIONS_SQL)
            product_sales = _query_df(conn, PRODUCT_SALES_SQL)
    except psycopg2.errors.UndefinedTable:
        return None

    return DashboardData(
        daily_sales=daily_sales,
        regional_sales=regional_sales,
        category_sales=category_sales,
        product_versions=product_versions,
        product_sales=product_sales,
    )


def compute_kpi_summary(daily_df: pd.DataFrame) -> dict[str, float | int]:
    if daily_df.empty:
        return {
            "net_revenue": 0.0,
            "net_items_revenue": 0.0,
            "net_gross_profit": 0.0,
            "gross_margin_pct": 0.0,
            "valid_orders": 0,
            "avg_order_value": 0.0,
            "cancellation_rate_pct": 0.0,
            "return_rate_pct": 0.0,
        }

    total_orders = float(pd.to_numeric(daily_df["total_orders"], errors="coerce").fillna(0).sum())
    valid_orders = int(pd.to_numeric(daily_df["valid_orders"], errors="coerce").fillna(0).sum())
    cancelled_orders = float(pd.to_numeric(daily_df["cancelled_orders"], errors="coerce").fillna(0).sum())
    returned_orders = float(pd.to_numeric(daily_df["returned_orders"], errors="coerce").fillna(0).sum())
    net_items_revenue = float(pd.to_numeric(daily_df["net_items_revenue"], errors="coerce").fillna(0).sum())
    net_revenue = float(pd.to_numeric(daily_df["net_revenue"], errors="coerce").fillna(0).sum())
    net_gross_profit = float(pd.to_numeric(daily_df["net_gross_profit"], errors="coerce").fillna(0).sum())

    non_cancelled_orders = total_orders - cancelled_orders

    gross_margin_pct = (net_gross_profit / net_items_revenue * 100.0) if net_items_revenue else 0.0
    avg_order_value = (net_revenue / valid_orders) if valid_orders else 0.0
    cancellation_rate_pct = (cancelled_orders / total_orders * 100.0) if total_orders else 0.0
    return_rate_pct = (returned_orders / non_cancelled_orders * 100.0) if non_cancelled_orders else 0.0

    return {
        "net_revenue": net_revenue,
        "net_items_revenue": net_items_revenue,
        "net_gross_profit": net_gross_profit,
        "gross_margin_pct": gross_margin_pct,
        "valid_orders": valid_orders,
        "avg_order_value": avg_order_value,
        "cancellation_rate_pct": cancellation_rate_pct,
        "return_rate_pct": return_rate_pct,
    }
