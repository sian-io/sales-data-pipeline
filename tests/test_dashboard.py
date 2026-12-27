from __future__ import annotations

import pandas as pd
import psycopg2
import pytest

from dashboard.queries import compute_kpi_summary, fetch_dashboard_frames


class _FakeCursor:
    def __init__(self, *, rows=None, description=None, exc=None):
        self._rows = rows if rows is not None else []
        self.description = description or []
        self._exc = exc
        self.executed: list[tuple[str, object]] = []
        self.closed = False

    def execute(self, sql, params=None):
        self.executed.append((sql, params))
        if self._exc is not None:
            raise self._exc

    def fetchall(self):
        return self._rows

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.closed = True
        return False


class _FakeConnection:
    def __init__(self, cursor: _FakeCursor):
        self._cursor = cursor
        self.closed = False

    def cursor(self):
        return self._cursor

    def close(self):
        self.closed = True


def test_load_dashboard_data_handles_missing_tables(monkeypatch):
    cursor = _FakeCursor(exc=psycopg2.errors.UndefinedTable('relation "gold.mart_daily_sales" does not exist'))
    conn = _FakeConnection(cursor)
    monkeypatch.setattr("dashboard.queries.psycopg2.connect", lambda dsn: conn)

    result = fetch_dashboard_frames("postgresql://unused")

    assert result is None
    assert conn.closed is True


def test_load_dashboard_data_handles_empty_tables(monkeypatch):
    description = [
        ("batch_date",),
        ("date_key",),
        ("total_orders",),
        ("valid_orders",),
        ("cancelled_orders",),
        ("returned_orders",),
    ]
    cursor = _FakeCursor(rows=[], description=description)
    conn = _FakeConnection(cursor)
    monkeypatch.setattr("dashboard.queries.psycopg2.connect", lambda dsn: conn)

    result = fetch_dashboard_frames("postgresql://unused")

    assert result is None
    assert conn.closed is True


def test_compute_kpi_summary_aggregates_correctly():
    daily_df = pd.DataFrame(
        [
            {
                "total_orders": 10,
                "valid_orders": 8,
                "cancelled_orders": 1,
                "returned_orders": 1,
                "net_items_revenue": 1000.0,
                "net_revenue": 1080.0,
                "net_gross_profit": 400.0,
            },
            {
                "total_orders": 20,
                "valid_orders": 16,
                "cancelled_orders": 2,
                "returned_orders": 2,
                "net_items_revenue": 2000.0,
                "net_revenue": 2160.0,
                "net_gross_profit": 800.0,
            },
        ]
    )

    summary = compute_kpi_summary(daily_df)

    assert summary["net_revenue"] == pytest.approx(3240.0)
    assert summary["net_items_revenue"] == pytest.approx(3000.0)
    assert summary["net_gross_profit"] == pytest.approx(1200.0)
    assert summary["gross_margin_pct"] == pytest.approx(40.0)
    assert summary["valid_orders"] == 24
    assert summary["avg_order_value"] == pytest.approx(135.0)
    assert summary["cancellation_rate_pct"] == pytest.approx(10.0)
    assert summary["return_rate_pct"] == pytest.approx(3 / 27 * 100.0)

    # Zero-order denominator safety
    empty_df = pd.DataFrame(
        [
            {
                "total_orders": 0,
                "valid_orders": 0,
                "cancelled_orders": 0,
                "returned_orders": 0,
                "net_items_revenue": 0.0,
                "net_revenue": 0.0,
                "net_gross_profit": 0.0,
            }
        ]
    )
    zero_summary = compute_kpi_summary(empty_df)

    assert zero_summary["net_revenue"] == 0.0
    assert zero_summary["net_items_revenue"] == 0.0
    assert zero_summary["net_gross_profit"] == 0.0
    assert zero_summary["gross_margin_pct"] == 0.0
    assert zero_summary["valid_orders"] == 0
    assert zero_summary["avg_order_value"] == 0.0
    assert zero_summary["cancellation_rate_pct"] == 0.0
    assert zero_summary["return_rate_pct"] == 0.0
