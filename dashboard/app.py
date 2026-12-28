from __future__ import annotations

import os

import altair as alt
import pandas as pd
import streamlit as st

from dashboard.queries import compute_kpi_summary, fetch_dashboard_frames

DEFAULT_DSN = "postgresql://admin:admin@postgres:5432/pipeline_db"

COLOR_REVENUE = "#2b8cbe"
COLOR_PROFIT = "#2ca25f"
COLOR_MARGIN = "#d99b26"
COLOR_COST = "#e05a47"
COLOR_MUTED = "#6b7280"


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


def _format_compact_currency(value: float) -> str:
    abs_val = abs(value)
    if abs_val >= 1_000_000:
        return f"${value / 1_000_000:.2f}M"
    if abs_val >= 1_000:
        return f"${value / 1_000:.1f}K"
    return f"${value:,.0f}"


def _build_revenue_profit_chart(daily_df: pd.DataFrame) -> alt.LayerChart:
    chart_df = daily_df.copy()
    chart_df["date"] = pd.to_datetime(chart_df["batch_date"])
    chart_df = chart_df.sort_values("date")

    long_df = chart_df.melt(
        id_vars=["date", "valid_orders", "gross_margin_pct"],
        value_vars=["net_revenue", "net_gross_profit"],
        var_name="metric_key",
        value_name="amount",
    )
    label_map = {
        "net_revenue": "Net Revenue",
        "net_gross_profit": "Gross Profit",
    }
    long_df["metric"] = long_df["metric_key"].map(label_map)

    color_scale = alt.Scale(
        domain=["Net Revenue", "Gross Profit"],
        range=[COLOR_REVENUE, COLOR_PROFIT],
    )

    base = alt.Chart(long_df).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %d")),
        color=alt.Color(
            "metric:N",
            scale=color_scale,
            legend=alt.Legend(
                title=None,
                orient="top",
                direction="horizontal",
                offset=8,
                symbolOpacity=1.0,
                symbolStrokeWidth=0,
                symbolType="square",
            ),
        ),
    )

    area = base.mark_area(opacity=0.14).encode(
        y=alt.Y("amount:Q", title="USD", stack=None, axis=alt.Axis(format="$,~s")),
    )

    line = base.mark_line(strokeWidth=2.2).encode(
        y=alt.Y("amount:Q", stack=None),
        tooltip=[
            alt.Tooltip("date:T", title="Date", format="%Y-%m-%d"),
            alt.Tooltip("metric:N", title="Metric"),
            alt.Tooltip("amount:Q", title="Amount", format="$,.2f"),
            alt.Tooltip("gross_margin_pct:Q", title="Daily Margin", format=".1f"),
            alt.Tooltip("valid_orders:Q", title="Valid Orders", format=","),
        ],
    )

    return (area + line).properties(height=270)


def _build_margin_chart(daily_df: pd.DataFrame) -> alt.LayerChart:
    chart_df = daily_df.copy()
    chart_df["date"] = pd.to_datetime(chart_df["batch_date"])
    chart_df = chart_df.sort_values("date")

    margin_min = float(chart_df["gross_margin_pct"].min())
    margin_max = float(chart_df["gross_margin_pct"].max())
    pad = max(1.0, (margin_max - margin_min) * 0.25)
    y_domain = [round(max(0.0, margin_min - pad), 1), round(margin_max + pad, 1)]
    chart_df["baseline"] = y_domain[0]

    base = alt.Chart(chart_df).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%b %d")),
    )

    y_enc = alt.Y(
        "gross_margin_pct:Q",
        title="Margin (%)",
        scale=alt.Scale(domain=y_domain, zero=False),
        axis=alt.Axis(labelExpr="format(datum.value, '.1f') + '%'"),
    )

    area = base.mark_area(opacity=0.14, color=COLOR_MARGIN, clip=True).encode(
        y=y_enc,
        y2="baseline:Q",
    )
    line = base.mark_line(strokeWidth=2.2, color=COLOR_MARGIN, clip=True).encode(
        y=y_enc,
        tooltip=[
            alt.Tooltip("date:T", title="Date", format="%Y-%m-%d"),
            alt.Tooltip("gross_margin_pct:Q", title="Gross Margin %", format=".2f"),
            alt.Tooltip("net_gross_profit:Q", title="Gross Profit", format="$,.2f"),
            alt.Tooltip("net_items_revenue:Q", title="Items Revenue", format="$,.2f"),
            alt.Tooltip("valid_orders:Q", title="Valid Orders", format=","),
        ],
    )

    return (area + line).properties(height=270)


def _build_bullet_bar_chart(
    df: pd.DataFrame,
    label_col: str,
    revenue_col: str,
    profit_col: str,
    revenue_label: str,
    height: int = 260,
) -> alt.Chart:
    ordered = df.sort_values(revenue_col, ascending=False).copy()
    sort_order = ordered[label_col].tolist()

    long_df = ordered.melt(
        id_vars=[label_col],
        value_vars=[revenue_col, profit_col],
        var_name="metric_key",
        value_name="amount",
    )
    metric_names = {
        revenue_col: revenue_label,
        profit_col: "Gross Profit",
    }
    long_df["metric"] = long_df["metric_key"].map(metric_names)

    color_scale = alt.Scale(
        domain=[revenue_label, "Gross Profit"],
        range=[COLOR_REVENUE, COLOR_PROFIT],
    )

    return (
        alt.Chart(long_df)
        .mark_bar(cornerRadiusEnd=3, size=14)
        .encode(
            y=alt.Y(f"{label_col}:N", title=None, sort=sort_order),
            yOffset=alt.YOffset("metric:N", sort=[revenue_label, "Gross Profit"]),
            x=alt.X("amount:Q", title=None, axis=alt.Axis(format="$,~s")),
            color=alt.Color(
                "metric:N",
                scale=color_scale,
                legend=alt.Legend(title=None, orient="top", direction="horizontal", offset=8),
            ),
            tooltip=[
                alt.Tooltip(f"{label_col}:N", title=label_col.replace("_", " ").title()),
                alt.Tooltip("metric:N", title="Metric"),
                alt.Tooltip("amount:Q", title="Amount", format="$,.2f"),
            ],
        )
        .properties(height=height)
    )


def _build_scd2_price_chart(history_df: pd.DataFrame) -> alt.Chart:
    chart_df = history_df.sort_values("effective_from").copy()
    long_df = chart_df.melt(
        id_vars=["version_label"],
        value_vars=["catalog_price", "unit_cost"],
        var_name="metric_key",
        value_name="amount",
    )
    long_df["metric"] = long_df["metric_key"].map(
        {
            "catalog_price": "Catalog Price",
            "unit_cost": "Unit Cost",
        }
    )
    version_order = chart_df["version_label"].tolist()

    return (
        alt.Chart(long_df)
        .mark_bar(cornerRadiusTopLeft=3, cornerRadiusTopRight=3)
        .encode(
            x=alt.X(
                "version_label:N",
                title=None,
                sort=version_order,
                scale=alt.Scale(paddingInner=0.35, paddingOuter=0.25),
                axis=alt.Axis(labelAngle=0),
            ),
            xOffset=alt.XOffset("metric:N", sort=["Catalog Price", "Unit Cost"]),
            y=alt.Y("amount:Q", title="USD", axis=alt.Axis(format="$,.0f")),
            color=alt.Color(
                "metric:N",
                scale=alt.Scale(
                    domain=["Catalog Price", "Unit Cost"],
                    range=[COLOR_REVENUE, COLOR_COST],
                ),
                legend=alt.Legend(title=None, orient="top", direction="horizontal", offset=8),
            ),
            tooltip=[
                alt.Tooltip("version_label:N", title="Version"),
                alt.Tooltip("metric:N", title="Metric"),
                alt.Tooltip("amount:Q", title="USD", format="$,.2f"),
            ],
        )
        .properties(height=265)
    )


@st.cache_data(ttl=60)
def _load_data(dsn: str):
    return fetch_dashboard_frames(dsn)


def main() -> None:
    st.set_page_config(page_title="Sales Analytics Dashboard", layout="wide")
    st.title("Sales Analytics Dashboard")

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

    ctrl_col1, ctrl_col2 = st.columns([4, 1], vertical_alignment="bottom")
    with ctrl_col1:
        date_selection = st.date_input(
            "Date Range",
            value=(min_date, max_date),
            min_value=min_date,
            max_value=max_date,
        )
    with ctrl_col2:
        if st.button("Refresh data", width="stretch"):
            _load_data.clear()
            st.rerun()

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

    daily_num = _to_numeric(
        daily_df,
        [
            "total_orders",
            "valid_orders",
            "cancelled_orders",
            "returned_orders",
            "net_revenue",
            "net_gross_profit",
            "net_items_revenue",
            "shipping_revenue",
            "gross_margin_pct",
            "avg_hours_to_ship",
            "avg_hours_to_deliver",
        ],
    )

    versions_df = _to_numeric(data.product_versions, ["unit_cost", "catalog_price"])
    version_counts = versions_df.groupby("product_id")["product_key"].nunique()
    multi_version_ids = set(version_counts[version_counts > 1].index)
    total_products = int(versions_df["product_id"].nunique()) if not versions_df.empty else 0

    span_days = (end_date - start_date).days + 1
    total_orders = int(daily_num["total_orders"].sum()) if not daily_num.empty else 0
    valid_orders_meta = int(daily_num["valid_orders"].sum()) if not daily_num.empty else 0
    avg_ship_h = float(daily_num["avg_hours_to_ship"].mean()) if not daily_num.empty else 0.0
    avg_deliver_h = float(daily_num["avg_hours_to_deliver"].mean()) if not daily_num.empty else 0.0

    st.caption(
        f"Gold star schema · Window: {start_date.isoformat()} to {end_date.isoformat()} ({span_days} days) · "
        f"Valid orders: {valid_orders_meta:,} / {total_orders:,} total · "
        f"Avg ship: {avg_ship_h:.1f}h · Avg deliver: {avg_deliver_h:.1f}h · "
        f"Catalog: {total_products} products ({len(multi_version_ids)} SCD2 revised)"
    )

    # KPI Strip (order-grain from gold.mart_daily_sales)
    kpis = compute_kpi_summary(daily_df)
    shipping_rev = float(daily_num["shipping_revenue"].sum()) if not daily_num.empty else 0.0
    cancelled_orders = int(daily_num["cancelled_orders"].sum()) if not daily_num.empty else 0
    returned_orders = int(daily_num["returned_orders"].sum()) if not daily_num.empty else 0

    kpi_cols = st.columns(5)
    kpi_cols[0].metric(
        "Net Revenue",
        f"${kpis['net_revenue']:,.0f}",
        delta=f"Items {_format_compact_currency(kpis['net_items_revenue'])} · Ship {_format_compact_currency(shipping_rev)}",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Total revenue from valid (non-cancelled, non-returned) orders, including shipping.",
    )
    kpi_cols[1].metric(
        "Gross Profit",
        f"${kpis['net_gross_profit']:,.0f}",
        delta=f"{kpis['gross_margin_pct']:.1f}% gross margin",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Net items revenue minus item cost across valid orders.",
    )
    kpi_cols[2].metric(
        "Valid Orders",
        f"{kpis['valid_orders']:,}",
        delta=f"${kpis['avg_order_value']:,.2f} avg order value",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Orders excluding Cancelled and Returned statuses.",
    )
    kpi_cols[3].metric(
        "Cancellation Rate",
        f"{kpis['cancellation_rate_pct']:.1f}%",
        delta=f"{cancelled_orders:,} cancelled orders",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Share of all orders that were cancelled.",
    )
    kpi_cols[4].metric(
        "Return Rate",
        f"{kpis['return_rate_pct']:.1f}%",
        delta=f"{returned_orders:,} returned orders",
        delta_color="off",
        delta_arrow="off",
        border=True,
        help="Share of non-cancelled orders that were returned.",
    )

    st.divider()

    # Daily Trends
    trend_left, trend_right = st.columns([3, 2], gap="large")
    with trend_left:
        st.subheader("Daily Revenue & Gross Profit")
        st.caption("Order-grain net totals across valid orders")
        if daily_num.empty:
            st.warning("No daily sales rows in selected date range.")
        else:
            st.altair_chart(_build_revenue_profit_chart(daily_num), width="stretch")

    with trend_right:
        st.subheader("Daily Gross Margin")
        st.caption("Net gross profit as a share of items revenue")
        if daily_num.empty:
            st.warning("No daily sales rows in selected date range.")
        else:
            st.altair_chart(_build_margin_chart(daily_num), width="stretch")

    st.divider()

    # Regional Performance & Category Breakdown
    left_col, right_col = st.columns(2, gap="large")

    with left_col:
        st.subheader("Regional Performance")
        st.caption("Order-grain revenue and profit by seller region")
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
            reg_agg["margin_pct"] = reg_agg.apply(
                lambda r: (r["net_gross_profit"] / r["net_revenue"] * 100.0)
                if r["net_revenue"]
                else 0.0,
                axis=1,
            )
            st.altair_chart(
                _build_bullet_bar_chart(
                    reg_agg,
                    label_col="region",
                    revenue_col="net_revenue",
                    profit_col="net_gross_profit",
                    revenue_label="Net Revenue",
                ),
                width="stretch",
            )
            st.dataframe(
                reg_agg,
                width="stretch",
                hide_index=True,
                column_config={
                    "region": st.column_config.TextColumn("Region"),
                    "valid_orders": st.column_config.NumberColumn("Orders", format="localized"),
                    "net_revenue": st.column_config.NumberColumn("Net Revenue", format="$%,.2f"),
                    "net_gross_profit": st.column_config.NumberColumn("Gross Profit", format="$%,.2f"),
                    "margin_pct": st.column_config.NumberColumn("Margin", format="%.1f%%"),
                },
            )

    with right_col:
        st.subheader("Category Breakdown")
        st.caption("Item-grain revenue and profit by product category")
        cat_num = _to_numeric(
            category_df,
            ["total_units", "net_items_revenue", "net_cost", "net_gross_profit"],
        )
        if cat_num.empty:
            st.warning("No category sales rows in selected date range.")
        else:
            cat_agg = (
                cat_num.groupby("category_name", as_index=False)[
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
            st.altair_chart(
                _build_bullet_bar_chart(
                    cat_agg,
                    label_col="category_name",
                    revenue_col="net_items_revenue",
                    profit_col="net_gross_profit",
                    revenue_label="Items Revenue",
                ),
                width="stretch",
            )
            st.dataframe(
                cat_agg,
                width="stretch",
                hide_index=True,
                column_config={
                    "category_name": st.column_config.TextColumn("Category"),
                    "total_units": st.column_config.NumberColumn("Units", format="localized"),
                    "net_items_revenue": st.column_config.NumberColumn("Items Revenue", format="$%,.2f"),
                    "net_gross_profit": st.column_config.NumberColumn("Gross Profit", format="$%,.2f"),
                    "margin_pct": st.column_config.NumberColumn("Margin", format="%.1f%%"),
                },
            )

    st.divider()

    # SCD Type 2 Product Price History & Margin Impact
    st.subheader("Product Price History (SCD Type 2)")
    st.caption("Compare catalog price, unit cost, and realized margin across historical product versions.")

    prod_sales_num = _to_numeric(
        product_sales_df,
        ["catalog_price", "unit_cost", "total_units", "net_items_revenue", "net_cost", "net_gross_profit"],
    )

    if versions_df.empty:
        st.warning("No product dimension records found.")
        return

    filter_col1, filter_col2, filter_col3 = st.columns([2, 3, 2], vertical_alignment="bottom")
    with filter_col3:
        revised_only = st.toggle(
            "Price-revised products only",
            value=bool(multi_version_ids),
            disabled=not bool(multi_version_ids),
        )

    scoped_versions = (
        versions_df[versions_df["product_id"].isin(multi_version_ids)]
        if revised_only and multi_version_ids
        else versions_df
    )
    all_categories = sorted(scoped_versions["category_name"].dropna().unique().tolist())

    with filter_col1:
        scd_category = st.selectbox(
            "Category",
            options=["All"] + all_categories,
            index=0,
        )

    cat_scoped = (
        scoped_versions
        if scd_category == "All"
        else scoped_versions[scoped_versions["category_name"] == scd_category]
    )
    product_options = sorted(cat_scoped["product_name"].dropna().unique().tolist())

    with filter_col2:
        selected_product = st.selectbox(
            "Product",
            options=product_options,
            index=0,
        )

    product_history = cat_scoped[cat_scoped["product_name"] == selected_product].copy()
    product_history = product_history.sort_values("effective_from").reset_index(drop=True)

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
    product_history["version_label"] = [
        f"v{idx + 1} (Current)" if is_curr else f"v{idx + 1} (Prior)"
        for idx, is_curr in enumerate(product_history["is_current"])
    ]
    product_history["effective_to_display"] = product_history["effective_to"].astype(str).replace(
        {"9999-12-31": "Present"}
    )
    product_history["effective_from_display"] = product_history["effective_from"].astype(str)

    display_cols = [
        "version_label",
        "sku",
        "effective_from_display",
        "effective_to_display",
        "unit_cost",
        "catalog_price",
        "total_units",
        "net_items_revenue",
        "net_gross_profit",
        "realized_margin_pct",
    ]
    col_config = {
        "version_label": st.column_config.TextColumn("Version"),
        "sku": st.column_config.TextColumn("SKU"),
        "effective_from_display": st.column_config.TextColumn("Effective From"),
        "effective_to_display": st.column_config.TextColumn("Effective To"),
        "unit_cost": st.column_config.NumberColumn("Unit Cost", format="$%,.2f"),
        "catalog_price": st.column_config.NumberColumn("Catalog Price", format="$%,.2f"),
        "total_units": st.column_config.NumberColumn("Units", format="localized"),
        "net_items_revenue": st.column_config.NumberColumn("Items Revenue", format="$%,.2f"),
        "net_gross_profit": st.column_config.NumberColumn("Gross Profit", format="$%,.2f"),
        "realized_margin_pct": st.column_config.NumberColumn("Margin", format="%.1f%%"),
    }

    if len(product_history) > 1:
        scd_left, scd_right = st.columns([2, 4], gap="large")
        with scd_left:
            st.altair_chart(_build_scd2_price_chart(product_history), width="stretch")
        with scd_right:
            prev_row = product_history.iloc[-2]
            curr_row = product_history.iloc[-1]
            price_delta = curr_row["catalog_price"] - prev_row["catalog_price"]
            cost_delta = curr_row["unit_cost"] - prev_row["unit_cost"]
            margin_delta = curr_row["realized_margin_pct"] - prev_row["realized_margin_pct"]
            price_sign = "+" if price_delta >= 0 else "-"
            cost_sign = "+" if cost_delta >= 0 else "-"

            m1, m2, m3 = st.columns(3)
            m1.metric(
                "Current Price",
                f"${curr_row['catalog_price']:,.2f}",
                delta=f"{price_sign}${abs(price_delta):,.2f} vs prior",
                border=True,
            )
            m2.metric(
                "Current Cost",
                f"${curr_row['unit_cost']:,.2f}",
                delta=f"{cost_sign}${abs(cost_delta):,.2f} vs prior",
                delta_color="inverse",
                border=True,
            )
            m3.metric(
                "Realized Margin",
                f"{curr_row['realized_margin_pct']:.1f}%",
                delta=f"{margin_delta:+.1f} pp vs prior",
                border=True,
            )
            st.dataframe(
                product_history[display_cols],
                width="stretch",
                hide_index=True,
                column_config=col_config,
            )
    else:
        st.dataframe(
            product_history[display_cols],
            width="stretch",
            hide_index=True,
            column_config=col_config,
        )


if __name__ == "__main__":
    main()
