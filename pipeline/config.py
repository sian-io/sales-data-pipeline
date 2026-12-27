from dataclasses import dataclass
import os


@dataclass(frozen=True)
class PipelineConfig:
    """Runtime configuration for Bronze ingestion and dbt execution."""

    api_base_url: str
    warehouse_db_dsn: str
    dbt_bin: str
    dbt_project_dir: str
    dbt_profiles_dir: str
    dbt_target_path: str = "/tmp/dbt/target"
    dbt_log_path: str = "/tmp/dbt/logs"

    @classmethod
    def from_env(cls) -> "PipelineConfig":
        """Build configuration from environment variables with container defaults."""
        return cls(
            api_base_url=os.getenv("API_BASE_URL", "http://api:8000"),
            warehouse_db_dsn=os.getenv(
                "WAREHOUSE_DB_DSN",
                "postgresql://admin:admin@postgres:5432/pipeline_db",
            ),
            dbt_bin=os.getenv("DBT_BIN", "/opt/airflow/dbt_venv/bin/dbt"),
            dbt_project_dir=os.getenv("DBT_PROJECT_DIR", "/opt/airflow/dbt"),
            dbt_profiles_dir=os.getenv("DBT_PROFILES_DIR", "/opt/airflow/dbt"),
            dbt_target_path=os.getenv("DBT_TARGET_PATH", "/tmp/dbt/target"),
            dbt_log_path=os.getenv("DBT_LOG_PATH", "/tmp/dbt/logs"),
        )
