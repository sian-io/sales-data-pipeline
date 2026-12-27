from datetime import datetime

from airflow.sdk import dag, get_current_context, task

from pipeline.bronze import ingest_bronze
from pipeline.dbt_runner import run_dbt


@dag(
    dag_id="etl_sales_pipeline",
    schedule="@daily",
    start_date=datetime(2025, 7, 1),
    catchup=False,
    max_active_runs=1,
    is_paused_upon_creation=True,
    default_args={"retries": 2},
    tags=["medallion", "postgres", "dbt"],
)
def etl_sales_pipeline() -> None:
    @task(task_id="ingest_bronze")
    def ingest_bronze_task() -> dict[str, int]:
        context = get_current_context()
        return ingest_bronze(context["ds"])

    @task(task_id="transform_silver")
    def transform_silver_task() -> None:
        run_dbt(["run", "--select", "path:models/silver"])

    @task(task_id="transform_gold")
    def transform_gold_task() -> None:
        run_dbt(["run", "--select", "path:models/gold"])

    @task(task_id="validate_warehouse")
    def validate_warehouse_task() -> None:
        run_dbt(["test"])

    ingest_bronze_task() >> transform_silver_task() >> transform_gold_task() >> validate_warehouse_task()


etl_sales_pipeline()
