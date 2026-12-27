import argparse
import datetime as dt

from airflow.models import DagBag
from airflow.utils.state import DagRunState, TaskInstanceState

DAG_ID = "etl_sales_pipeline"
EXPECTED_TASKS = (
    "ingest_bronze",
    "transform_silver",
    "transform_gold",
    "validate_warehouse",
)


def run_dag_test(batch_date: dt.date) -> None:
    """Execute etl_sales_pipeline for batch_date and enforce strict task success."""
    dag_bag = DagBag(include_examples=False)
    if dag_bag.import_errors:
        print(f"[dag-test] DAG import errors: {dag_bag.import_errors}")
        raise SystemExit(1)

    dag = dag_bag.get_dag(DAG_ID)
    if dag is None:
        print(f"[dag-test] DAG {DAG_ID!r} not found in DagBag.")
        raise SystemExit(1)

    logical_date = dt.datetime(batch_date.year, batch_date.month, batch_date.day, tzinfo=dt.timezone.utc)
    dr = dag.test(logical_date=logical_date)

    if dr is None:
        print(f"[dag-test] dag.test() returned None for {DAG_ID} @ {logical_date.isoformat()}.")
        raise SystemExit(1)

    tis = {ti.task_id: ti.state for ti in dr.get_task_instances()}
    print(f"[dag-test] DagRun state={dr.state} run_id={dr.run_id} tasks={tis}")

    if dr.state != DagRunState.SUCCESS:
        print(f"[dag-test] FAILED: expected DagRunState.SUCCESS, got {dr.state!r}.")
        raise SystemExit(1)

    failed_or_missing = {
        task_id: tis.get(task_id)
        for task_id in EXPECTED_TASKS
        if tis.get(task_id) != TaskInstanceState.SUCCESS
    }
    if failed_or_missing:
        print(f"[dag-test] FAILED: non-SUCCESS tasks: {failed_or_missing}")
        raise SystemExit(1)

    print(f"[dag-test] SUCCESS: all {len(EXPECTED_TASKS)} tasks succeeded for {batch_date.isoformat()}.")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run strict end-to-end Airflow dag.test() verification.")
    parser.add_argument("batch_date", type=dt.date.fromisoformat, help="Logical batch date (YYYY-MM-DD).")
    args = parser.parse_args(argv)
    run_dag_test(args.batch_date)


if __name__ == "__main__":
    main()
