import datetime as dt

import pytest

from scripts import backfill
from scripts.backfill import resolve_date_range, run_backfill


def test_resolve_date_range_from_days():
    dates = resolve_date_range(days=3, end_date=dt.date(2026, 3, 2))
    assert dates == [dt.date(2026, 2, 28), dt.date(2026, 3, 1), dt.date(2026, 3, 2)]


def test_resolve_date_range_from_explicit_bounds():
    dates = resolve_date_range(start_date=dt.date(2026, 3, 1), end_date=dt.date(2026, 3, 3))
    assert dates == [dt.date(2026, 3, 1), dt.date(2026, 3, 2), dt.date(2026, 3, 3)]


def test_resolve_date_range_defaults_to_45_days_ending_yesterday():
    expected_end = dt.datetime.now(dt.timezone.utc).date() - dt.timedelta(days=1)
    dates = resolve_date_range()
    assert len(dates) == 45
    assert dates[-1] == expected_end
    assert dates[0] == expected_end - dt.timedelta(days=44)


def test_resolve_date_range_rejects_inverted_bounds():
    with pytest.raises(ValueError, match="start_date"):
        resolve_date_range(start_date=dt.date(2026, 3, 5), end_date=dt.date(2026, 3, 1))


def test_resolve_date_range_rejects_non_positive_days():
    with pytest.raises(ValueError, match="days"):
        resolve_date_range(days=0, end_date=dt.date(2026, 3, 1))


def test_run_backfill_ingests_each_day_then_runs_dbt_build_once(monkeypatch):
    calls: list[tuple[str, object]] = []

    def fake_ingest_bronze(batch_date, config=None):
        calls.append(("ingest", batch_date))
        return {"raw_orders": 10}

    def fake_run_dbt(args, config=None):
        calls.append(("dbt", args))

    monkeypatch.setattr(backfill, "ingest_bronze", fake_ingest_bronze)
    monkeypatch.setattr(backfill, "run_dbt", fake_run_dbt)

    dates = [dt.date(2026, 2, 28), dt.date(2026, 3, 1), dt.date(2026, 3, 2)]
    run_backfill(dates)

    assert calls == [
        ("ingest", dt.date(2026, 2, 28)),
        ("ingest", dt.date(2026, 3, 1)),
        ("ingest", dt.date(2026, 3, 2)),
        ("dbt", ["build"]),
    ]


def test_run_backfill_skip_dbt_skips_dbt_build(monkeypatch):
    calls: list[tuple[str, object]] = []

    def fake_ingest_bronze(batch_date, config=None):
        calls.append(("ingest", batch_date))
        return {"raw_orders": 5}

    def fake_run_dbt(args, config=None):
        calls.append(("dbt", args))

    monkeypatch.setattr(backfill, "ingest_bronze", fake_ingest_bronze)
    monkeypatch.setattr(backfill, "run_dbt", fake_run_dbt)

    dates = [dt.date(2026, 3, 1), dt.date(2026, 3, 2)]
    run_backfill(dates, skip_dbt=True)

    assert calls == [
        ("ingest", dt.date(2026, 3, 1)),
        ("ingest", dt.date(2026, 3, 2)),
    ]


def test_main_parses_args_and_runs_backfill(monkeypatch):
    captured: dict[str, object] = {}

    def fake_run_backfill(dates, skip_dbt=False):
        captured["dates"] = dates
        captured["skip_dbt"] = skip_dbt

    monkeypatch.setattr(backfill, "run_backfill", fake_run_backfill)

    backfill.main(["--start-date", "2026-03-01", "--end-date", "2026-03-02", "--skip-dbt"])

    assert captured == {
        "dates": [dt.date(2026, 3, 1), dt.date(2026, 3, 2)],
        "skip_dbt": True,
    }
