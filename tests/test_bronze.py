import datetime as dt
from unittest.mock import MagicMock, patch

import pytest
import requests

from pipeline.bronze import fetch_endpoint, ingest_bronze, load_raw_table
from pipeline.config import PipelineConfig
from pipeline.dbt_runner import run_dbt


def test_pipeline_config_from_env_defaults_and_overrides(monkeypatch):
    for var in (
        "API_BASE_URL",
        "WAREHOUSE_DB_DSN",
        "DBT_BIN",
        "DBT_PROJECT_DIR",
        "DBT_PROFILES_DIR",
        "DBT_TARGET_PATH",
        "DBT_LOG_PATH",
    ):
        monkeypatch.delenv(var, raising=False)

    default_cfg = PipelineConfig.from_env()
    assert default_cfg.api_base_url == "http://api:8000"
    assert default_cfg.warehouse_db_dsn == "postgresql://admin:admin@postgres:5432/pipeline_db"
    assert default_cfg.dbt_bin == "/opt/airflow/dbt_venv/bin/dbt"
    assert default_cfg.dbt_project_dir == "/opt/airflow/dbt"
    assert default_cfg.dbt_profiles_dir == "/opt/airflow/dbt"
    assert default_cfg.dbt_target_path == "/tmp/dbt/target"
    assert default_cfg.dbt_log_path == "/tmp/dbt/logs"

    monkeypatch.setenv("API_BASE_URL", "http://localhost:8000")
    monkeypatch.setenv("WAREHOUSE_DB_DSN", "postgresql://u:p@host:5432/db")
    monkeypatch.setenv("DBT_BIN", "/custom/dbt")
    monkeypatch.setenv("DBT_PROJECT_DIR", "/custom/proj")
    monkeypatch.setenv("DBT_PROFILES_DIR", "/custom/prof")
    monkeypatch.setenv("DBT_TARGET_PATH", "/custom/target")
    monkeypatch.setenv("DBT_LOG_PATH", "/custom/logs")

    custom_cfg = PipelineConfig.from_env()
    assert custom_cfg == PipelineConfig(
        api_base_url="http://localhost:8000",
        warehouse_db_dsn="postgresql://u:p@host:5432/db",
        dbt_bin="/custom/dbt",
        dbt_project_dir="/custom/proj",
        dbt_profiles_dir="/custom/prof",
        dbt_target_path="/custom/target",
        dbt_log_path="/custom/logs",
    )


def test_fetch_endpoint_returns_json_and_raises_on_http_error():
    ok_resp = MagicMock()
    ok_resp.json.return_value = [{"customer_id": 1}]
    ok_resp.raise_for_status.return_value = None

    with patch("pipeline.bronze.requests.get", return_value=ok_resp) as mock_get:
        result = fetch_endpoint("http://api:8000/", "/orders", params={"date": "2026-03-05"}, timeout=15)

    assert result == [{"customer_id": 1}]
    mock_get.assert_called_once_with(
        "http://api:8000/orders",
        params={"date": "2026-03-05"},
        timeout=15,
    )
    ok_resp.raise_for_status.assert_called_once()

    err_resp = MagicMock()
    err_resp.raise_for_status.side_effect = requests.HTTPError("503 Server Error")
    with patch("pipeline.bronze.requests.get", return_value=err_resp):
        with pytest.raises(requests.HTTPError, match="503"):
            fetch_endpoint("http://api:8000", "/orders", params={"date": "2026-03-05"})


def test_load_raw_table_raises_on_empty_records():
    mock_conn = MagicMock()
    with pytest.raises(ValueError, match="empty"):
        load_raw_table(mock_conn, "raw_orders", "order_id", "order_id", dt.date(2026, 3, 5), [])
    mock_conn.cursor.assert_not_called()


def test_load_raw_table_rejects_unknown_table():
    mock_conn = MagicMock()
    with pytest.raises(ValueError, match="Unsupported"):
        load_raw_table(mock_conn, "raw_evil", "id", "id", dt.date(2026, 3, 5), [{"id": 1}])
    with pytest.raises(ValueError, match="Unsupported"):
        load_raw_table(mock_conn, "raw_orders", "evil_col", "order_id", dt.date(2026, 3, 5), [{"order_id": 1}])
    mock_conn.cursor.assert_not_called()


def test_load_raw_table_replaces_existing_batch_date():
    mock_conn = MagicMock()
    mock_cursor = mock_conn.cursor.return_value.__enter__.return_value
    call_order = []
    mock_cursor.execute.side_effect = lambda *args, **kwargs: call_order.append("delete")

    records = [
        {"order_id": 20260305000001, "status": "Delivered"},
        {"order_id": 20260305000002, "status": "Cancelled"},
    ]

    with patch("pipeline.bronze.psycopg2.extras.execute_values") as mock_exec_values:
        mock_exec_values.side_effect = lambda *args, **kwargs: call_order.append("insert")
        loaded = load_raw_table(
            mock_conn,
            "raw_orders",
            "order_id",
            "order_id",
            dt.date(2026, 3, 5),
            records,
        )

    assert loaded == 2
    assert call_order == ["delete", "insert"]
    delete_sql, delete_params = mock_cursor.execute.call_args[0]
    assert "DELETE FROM bronze.raw_orders WHERE batch_date = %s" in delete_sql
    assert delete_params == (dt.date(2026, 3, 5),)

    exec_cur, insert_sql, rows = mock_exec_values.call_args[0]
    assert exec_cur is mock_cursor
    assert "INSERT INTO bronze.raw_orders (batch_date, order_id, payload) VALUES %s" in insert_sql
    assert len(rows) == 2
    assert rows[0][0] == dt.date(2026, 3, 5)
    assert rows[0][1] == 20260305000001
    assert rows[0][2].adapted == records[0]


def test_ingest_bronze_fetches_all_four_endpoints_commits_atomically_and_closes_connection():
    cfg = PipelineConfig(
        api_base_url="http://api:8000",
        warehouse_db_dsn="postgresql://admin:admin@postgres:5432/pipeline_db",
        dbt_bin="/opt/airflow/dbt_venv/bin/dbt",
        dbt_project_dir="/opt/airflow/dbt",
        dbt_profiles_dir="/opt/airflow/dbt",
    )

    payloads = {
        "http://api:8000/customers": [{"customer_id": 1}, {"customer_id": 2}],
        "http://api:8000/sellers": [{"seller_id": 10}],
        "http://api:8000/products": [{"product_id": 100}, {"product_id": 101}, {"product_id": 102}],
        "http://api:8000/orders": [{"order_id": 20260305000001}],
    }

    def fake_get(url, params=None, timeout=30):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        resp.json.return_value = payloads[url]
        return resp

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn

    with (
        patch("pipeline.bronze.requests.get", side_effect=fake_get) as mock_get,
        patch("pipeline.bronze.psycopg2.connect", return_value=mock_conn) as mock_connect,
        patch("pipeline.bronze.psycopg2.extras.execute_values") as mock_exec_values,
    ):
        counts = ingest_bronze("2026-03-05", config=cfg)

    assert counts == {
        "raw_customers": 2,
        "raw_sellers": 1,
        "raw_products": 3,
        "raw_orders": 1,
    }
    assert mock_get.call_count == 4
    calls = [(c.args[0], c.kwargs.get("params")) for c in mock_get.call_args_list]
    assert calls == [
        ("http://api:8000/customers", None),
        ("http://api:8000/sellers", None),
        ("http://api:8000/products", {"date": "2026-03-05"}),
        ("http://api:8000/orders", {"date": "2026-03-05"}),
    ]
    mock_connect.assert_called_once_with(cfg.warehouse_db_dsn)
    mock_conn.__enter__.assert_called_once()
    mock_conn.__exit__.assert_called_once_with(None, None, None)
    mock_conn.close.assert_called_once()
    assert mock_exec_values.call_count == 4


def test_ingest_bronze_does_not_open_db_on_http_failure():
    cfg = PipelineConfig.from_env()
    with (
        patch("pipeline.bronze.requests.get", side_effect=requests.ConnectionError("api down")),
        patch("pipeline.bronze.psycopg2.connect") as mock_connect,
    ):
        with pytest.raises(requests.ConnectionError):
            ingest_bronze(dt.date(2026, 3, 5), config=cfg)

    mock_connect.assert_not_called()


def test_ingest_bronze_closes_connection_on_db_error():
    cfg = PipelineConfig.from_env()

    def fake_get(url, params=None, timeout=30):
        resp = MagicMock()
        resp.raise_for_status.return_value = None
        if url.endswith("/customers"):
            resp.json.return_value = [{"customer_id": 1}]
        elif url.endswith("/sellers"):
            resp.json.return_value = [{"seller_id": 1}]
        elif url.endswith("/products"):
            resp.json.return_value = [{"product_id": 1}]
        else:
            resp.json.return_value = [{"order_id": 1}]
        return resp

    mock_conn = MagicMock()
    mock_conn.__enter__.return_value = mock_conn

    with (
        patch("pipeline.bronze.requests.get", side_effect=fake_get),
        patch("pipeline.bronze.psycopg2.connect", return_value=mock_conn),
        patch("pipeline.bronze.psycopg2.extras.execute_values", side_effect=RuntimeError("db failure")),
    ):
        with pytest.raises(RuntimeError, match="db failure"):
            ingest_bronze(dt.date(2026, 3, 5), config=cfg)

    assert mock_conn.__exit__.call_count == 1
    assert mock_conn.__exit__.call_args[0][0] is RuntimeError
    mock_conn.close.assert_called_once()


def test_run_dbt_invokes_configured_binary_with_writable_paths(monkeypatch):
    monkeypatch.setenv("DBT_BIN", "/opt/airflow/dbt_venv/bin/dbt")
    monkeypatch.setenv("DBT_PROJECT_DIR", "/opt/airflow/dbt")
    monkeypatch.setenv("DBT_PROFILES_DIR", "/opt/airflow/dbt")
    monkeypatch.setenv("DBT_TARGET_PATH", "/tmp/dbt/target")
    monkeypatch.setenv("DBT_LOG_PATH", "/tmp/dbt/logs")

    with patch("pipeline.dbt_runner.subprocess.run") as mock_run:
        run_dbt(["run", "--select", "silver+"])

    mock_run.assert_called_once()
    cmd = mock_run.call_args.args[0]
    kwargs = mock_run.call_args.kwargs
    assert cmd == [
        "/opt/airflow/dbt_venv/bin/dbt",
        "run",
        "--select",
        "silver+",
        "--project-dir",
        "/opt/airflow/dbt",
        "--profiles-dir",
        "/opt/airflow/dbt",
    ]
    assert kwargs["check"] is True
    assert kwargs["env"]["DBT_TARGET_PATH"] == "/tmp/dbt/target"
    assert kwargs["env"]["DBT_LOG_PATH"] == "/tmp/dbt/logs"
