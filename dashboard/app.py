from __future__ import annotations

import os

import pandas as pd
import streamlit as st

from dashboard.queries import compute_kpi_summary, fetch_dashboard_frames

DEFAULT_DSN = "postgresql://admin:admin@postgres:5432/pipeline_db"


def _to_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    out = df.copy()
    for col in columns:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").fillna(0.0)
    return out


def _filter_by_date(df: pd.DataFrame, start_date, end_date) -> pd.DataFrame:
    if df.empty or "batch_date" not in df.columns:
        return df.copy()
    dates = pd.to_datetime(df["batch_date"]).dt.date
    mask = (dates >= start_date) & (dates <= end_date)
    return df.loc[mask].copy()


@st.cache_data(ttl=60)
def _load_data(dsn: str):
    return fetch_dashboard_frames(dsn)


def main() -> None:
    st.set_page_config(page_title="Sales Analytics (Gold)", layout="wide")
    st.title("Sales Analytics Dashboard")
    st.caption("Gold dimensional model metrics")

    dsn = os.getenv("WAREHOUSE_DB_DSN", DEFAULT_DSN)
    data = _load_data(dsn)

    if data is None:
        st.info(
            "No Gold warehouse data found yet. Run the backfill command to populate the mart:\n\n"
            "`docker compose exec airflow python -m scripts.backfill --days 45`"
        )
        return

    all_dates = pd.to_datetime(data.daily_sales["batch_date"]).dt.date
    min_date = all_dates.min()
    max_date = all_dates.max()

    st.sidebar.header("Filters")
    date_selection = st.sidebar.date_input(
        "Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )
    if isinstance(date_selection, tuple) and len(date_selection) == 2:
        start_date, end_date = date_selection
    elif isinstance(date_selection, tuple) and len(date_selection) == 1:
        start_date = end_date = date_selection[0]
    elif isinstance(date_selection, tuple) and len(date_selection) == 0:
        start_date, end_date = min_date, max_date
    else:
        start_date = end_date = date_selection

    daily_df = _filter_by_date(data.daily_sales, start_date, end_date)
    regional_df = _filter_by_date(data.regional_sales, start_date, end_date)
    category_df = _filter_by_date(data.category_sales, start_date, end_date)
    product_sales_df = _filter_by_date(data.product_sales, start_date, end_date)

    # Section 1: Executive KPI Row (order-grain from gold.mart_daily_sales)
    st.subheader("1. Executive KPIs")
    kpis = compute_kpi_summary(daily_df)
    kpi_cols = st.columns(4)
    kpi_cols[0].metric("Net Revenue", f"${kpis['net_revenue']:,.2f}")
    kpi_cols[1].metric("Net Gross Profit", f"${kpis['net_gross_profit']:,.2f}")
    kpi_cols[2].metric("Gross Margin", f"{kpis['gross_margin_pct']:.1f}%")
    kpi_cols[3].metric("Valid Orders", f"{kpis['valid_orders']:,}")

    kpi_cols_2 = st.columns(4)
    kpi_cols_2[0].metric("Avg Order Value", f"${kpis['avg_order_value']:,.2f}")
    kpi_cols_2[1].metric("Net Items Revenue", f"${kpis['net_items_revenue']:,.2f}")
    kpi_cols_2[2].metric("Cancellation Rate", f"{kpis['cancellation_rate_pct']:.1f}%")
    kpi_cols_2[3].metric("Return Rate", f"{kpis['return_rate_pct']:.1f}%")

    # Section 2: Daily Revenue & Gross Profit Trend (gold.mart_daily_sales)
    st.subheader("2. Daily Revenue & Gross Profit Trend")
    trend_df = _to_numeric(daily_df, ["net_revenue", "net_gross_profit", "net_items_revenue"])
    if trend_df.empty:
        st.warning("No daily sales rows in selected date range.")
    else:
        trend_chart = trend_df.set_index(pd.to_datetime(trend_df["batch_date"]))[
            ["net_revenue", "net_gross_profit"]
        ]
        st.line_chart(trend_chart)

    # Section 3: Regional Seller Performance & Item-Level Category Breakdown
    st.subheader("3. Regional Seller Performance & Category Breakdown")
    left_col, right_col = st.columns(2)

    with left_col:
        st.markdown("**Regional Seller Performance (order-grain)**")
        reg_num = _to_numeric(
            regional_df,
            ["total_orders", "valid_orders", "net_revenue", "net_gross_profit"],
        )
        if reg_num.empty:
            st.warning("No regional sales rows in selected date range.")
        else:
            reg_agg = (
                reg_num.groupby("region", as_index=False)[
                    ["valid_orders", "net_revenue", "net_gross_profit"]
                ]
                .sum()
                .sort_values("net_revenue", ascending=False)
            )
            st.bar_chart(reg_agg.set_index("region")[["net_revenue", "net_gross_profit"]])
            st.dataframe(reg_agg, use_container_width=True, hide_index=True)

    with right_col:
        st.markdown("**Item-Level Category Breakdown**")
        cat_num = _to_numeric(
            category_df,
            ["total_units", "net_items_revenue", "net_cost", "net_gross_profit"],
        )
        if cat_num.empty:
            st.warning("No category sales rows in selected date range.")
        else:
            categories = sorted(cat_num["category_name"].dropna().unique().tolist())
            selected_categories = st.multiselect(
                "Filter Categories",
                options=categories,
                default=categories,
            )
            filtered_cat = cat_num[cat_num["category_name"].isin(selected_categories)]
            if filtered_cat.empty:
                st.warning("Select at least one category.")
            else:
                cat_agg = (
                    filtered_cat.groupby("category_name", as_index=False)[
                        ["total_units", "net_items_revenue", "net_gross_profit"]
                    ]
                    .sum()
                    .sort_values("net_items_revenue", ascending=False)
                )
                cat_agg["margin_pct"] = cat_agg.apply(
                    lambda r: (r["net_gross_profit"] / r["net_items_revenue"] * 100.0)
                    if r["net_items_revenue"]
                    else 0.0,
                    axis=1,
                )
                st.bar_chart(cat_agg.set_index("category_name")[["net_items_revenue", "net_gross_profit"]])
                st.dataframe(cat_agg, use_container_width=True, hide_index=True)

    # Section 4: SCD Type 2 Product Price History & Margin Impact
    st.subheader("4. SCD Type 2 Product Price History & Margin Impact")
    versions_df = _to_numeric(data.product_versions, ["unit_cost", "catalog_price"])
    prod_sales_num = _to_numeric(
        product_sales_df,
        ["catalog_price", "unit_cost", "total_units", "net_items_revenue", "net_cost", "net_gross_profit"],
    )

    if versions_df.empty:
        st.warning("No product dimension records found.")
        return

    version_counts = versions_df.groupby("product_id")["product_key"].nunique()
    multi_version_ids = set(version_counts[version_counts > 1].index)

    filter_col1, filter_col2 = st.columns(2)
    all_categories = sorted(versions_df["category_name"].dropna().unique().tolist())
    with filter_col1:
        scd_category = st.selectbox(
            "Category",
            options=["All"] + all_categories,
            index=0,
        )

    scoped_versions = (
        versions_df if scd_category == "All" else versions_df[versions_df["category_name"] == scd_category]
    )
    product_options = sorted(scoped_versions["product_name"].dropna().unique().tolist())
    default_idx = 0
    for idx, name in enumerate(product_options):
        pid = scoped_versions.loc[scoped_versions["product_name"] == name, "product_id"].iloc[0]
        if pid in multi_version_ids:
            default_idx = idx
            break

    with filter_col2:
        selected_product = st.selectbox(
            "Product",
            options=product_options,
            index=default_idx if product_options else 0,
        )

    product_history = scoped_versions[scoped_versions["product_name"] == selected_product].copy()
    if not prod_sales_num.empty:
        sales_by_key = (
            prod_sales_num[prod_sales_num["product_name"] == selected_product]
            .groupby("product_key", as_index=False)[
                ["total_units", "net_items_revenue", "net_cost", "net_gross_profit"]
            ]
            .sum()
        )
        product_history = product_history.merge(sales_by_key, on="product_key", how="left")
    else:
        for col in ["total_units", "net_items_revenue", "net_cost", "net_gross_profit"]:
            product_history[col] = 0.0

    for col in ["total_units", "net_items_revenue", "net_cost", "net_gross_profit"]:
        product_history[col] = product_history[col].fillna(0.0)

    product_history["realized_margin_pct"] = product_history.apply(
        lambda r: (r["net_gross_profit"] / r["net_items_revenue"] * 100.0)
        if r["net_items_revenue"]
        else 0.0,
        axis=1,
    )

    display_cols = [
        "sku",
        "effective_from",
        "effective_to",
        "is_current",
        "unit_cost",
        "catalog_price",
        "total_units",
        "net_items_revenue",
        "net_gross_profit",
        "realized_margin_pct",
    ]
    st.dataframe(
        product_history[display_cols].sort_values("effective_from"),
        use_container_width=True,
        hide_index=True,
    )

    if len(product_history) > 1:
        st.caption(
            f"Showing {len(product_history)} SCD Type 2 versions for {selected_product} "
            "(before/after price and realized margin)."
        )


if __name__ == "__main__":
    main()
