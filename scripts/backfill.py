import argparse
import datetime as dt

from pipeline.bronze import ingest_bronze
from pipeline.dbt_runner import run_dbt


def resolve_date_range(
    days: int | None = None,
    start_date: dt.date | None = None,
    end_date: dt.date | None = None,
) -> list[dt.date]:
    """Return an inclusive, chronological list of batch dates for backfill."""
    if days is not None and days <= 0:
        raise ValueError(f"days must be positive, got {days}")

    resolved_end = end_date or (dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1))

    if start_date is not None:
        resolved_start = start_date
    else:
        resolved_days = days if days is not None else 45
        resolved_start = resolved_end - dt.timedelta(days=resolved_days - 1)

    if resolved_start > resolved_end:
        raise ValueError(
            f"start_date ({resolved_start.isoformat()}) must be on or before "
            f"end_date ({resolved_end.isoformat()})"
        )

    span = (resolved_end - resolved_start).days + 1
    return [resolved_start + dt.timedelta(days=offset) for offset in range(span)]


def run_backfill(dates: list[dt.date], skip_dbt: bool = False) -> None:
    """Ingest each batch date into bronze in order, then run dbt build once."""
    for batch_date in dates:
        counts = ingest_bronze(batch_date)
        print(f"[backfill] {batch_date.isoformat()}: {counts}")

    if not skip_dbt:
        print("[backfill] Running dbt build...")
        run_dbt(["build"])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Backfill bronze batches and rebuild dbt models.")
    parser.add_argument("--days", type=int, default=None, help="Number of days to backfill (default: 45).")
    parser.add_argument("--start-date", type=dt.date.fromisoformat, default=None, help="Inclusive start date (YYYY-MM-DD).")
    parser.add_argument("--end-date", type=dt.date.fromisoformat, default=None, help="Inclusive end date (YYYY-MM-DD).")
    parser.add_argument("--skip-dbt", action="store_true", help="Only ingest bronze without running dbt build.")
    args = parser.parse_args(argv)

    dates = resolve_date_range(days=args.days, start_date=args.start_date, end_date=args.end_date)
    run_backfill(dates, skip_dbt=args.skip_dbt)


if __name__ == "__main__":
    main()
