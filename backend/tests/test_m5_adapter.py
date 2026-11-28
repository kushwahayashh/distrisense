"""Synthetic-only fixtures; no Kaggle records or source data are committed."""
import csv
import datetime as dt

import pandas as pd
import pytest

from src import config
from src.m5_adapter import FIRST_DAY, ITEMS, START, STORES, M5InputError, adapt_m5, main
from src.schemas import to_weekly


@pytest.fixture
def m5_files(tmp_path):
    calendar = tmp_path / "calendar.csv"
    sales = tmp_path / "sales_train_validation.csv"
    days = [f"d_{FIRST_DAY + n}" for n in range(52 * 7)]
    with calendar.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["date", "d"])
        for n, day in enumerate(days):
            writer.writerow([(START + dt.timedelta(days=n)).isoformat(), day])
    with sales.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "item_id", "dept_id", "cat_id", "store_id", "state_id", *days, "d_1914"])
        for store in STORES:
            for item in ITEMS:
                # A zero-sales series must remain zero; one is used for all others.
                value = 0 if (store, item) == (STORES[0], ITEMS[0]) else 1
                writer.writerow([f"{store}/{item}", item, "FOODS_1", "FOODS", store, store[:2],
                                 *([value] * len(days)), 999999])
    return sales, calendar


def rewrite(path, *, header=None, row=None, column=None, value=None, drop_row=None):
    with path.open(newline="") as f:
        reader = csv.reader(f)
        fields, rows = next(reader), list(reader)
    if header is not None:
        fields[fields.index(header)] = value
    if row is not None:
        rows[row][fields.index(column)] = value
    if drop_row is not None:
        rows.pop(drop_row)
    with path.open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(fields)
        writer.writerows(rows)


def test_40_pairs_52_monday_weeks_no_future_sales(m5_files):
    sales, calendar = m5_files
    result = adapt_m5(sales, calendar)
    assert list(result.columns) == ["week_start", "store_id", "sku_id", "units_sold"]
    assert len(result) == 40 * 52
    assert result.week_start.min() == "2015-04-27"
    assert result.week_start.max() == "2016-04-18"
    assert len(set(zip(result.store_id, result.sku_id))) == 40
    assert (result.loc[(result.store_id == "S01") & (result.sku_id == "K01"), "units_sold"] == 0).all()
    assert (result.loc[(result.store_id == "S02") & (result.sku_id == "K05"), "units_sold"] == 7).all()
    assert to_weekly(result).week.max() == config.N_HISTORY_WEEKS
    rewrite(sales, row=0, column="d_1914", value="not-training-data")
    pd.testing.assert_frame_equal(result, adapt_m5(sales, calendar))


@pytest.mark.parametrize("value", ["", "-1", "0.5", "NaN", "inf", " 3"])
def test_invalid_daily_sales_rejected_with_location(m5_files, value):
    sales, calendar = m5_files
    rewrite(sales, row=0, column="d_1550", value=value)
    with pytest.raises(M5InputError, match=r"sales_train_validation.csv: row 2, column d_1550:"):
        adapt_m5(sales, calendar)


def test_missing_pair_rejected(m5_files):
    sales, calendar = m5_files
    rewrite(sales, drop_row=0)
    with pytest.raises(M5InputError, match="missing selected pairs"):
        adapt_m5(sales, calendar)


def test_duplicate_pair_rejected(m5_files):
    sales, calendar = m5_files
    rewrite(sales, row=1, column="item_id", value=ITEMS[0])
    with pytest.raises(M5InputError, match="duplicate selected pair"):
        adapt_m5(sales, calendar)


@pytest.mark.parametrize("field,value", [("date", "bad-date"), ("d", "d_9999")])
def test_calendar_rejects_invalid_mapping(m5_files, field, value):
    sales, calendar = m5_files
    rewrite(calendar, row=0, column=field, value=value)
    with pytest.raises(M5InputError, match="calendar.csv: row 2"):
        adapt_m5(sales, calendar)


def test_calendar_rejects_missing_day(m5_files):
    sales, calendar = m5_files
    rewrite(calendar, drop_row=0)
    with pytest.raises(M5InputError, match="missing required calendar day"):
        adapt_m5(sales, calendar)


def test_calendar_rejects_duplicate_day(m5_files):
    sales, calendar = m5_files
    rewrite(calendar, row=1, column="d", value="d_1550")
    with pytest.raises(M5InputError, match="duplicate day identifier"):
        adapt_m5(sales, calendar)


def test_calendar_rejects_duplicate_date(m5_files):
    sales, calendar = m5_files
    rewrite(calendar, row=1, column="date", value=START.isoformat())
    with pytest.raises(M5InputError, match="expected d_1550"):
        adapt_m5(sales, calendar)


def test_bad_header_and_wrong_file_rejected(m5_files):
    sales, calendar = m5_files
    rewrite(sales, header="d_1550", value="missing")
    with pytest.raises(M5InputError, match="header"):
        adapt_m5(sales, calendar)
    with pytest.raises(M5InputError, match="evaluation data is excluded"):
        adapt_m5(sales.with_name("sales_train_evaluation.csv"), calendar)


def test_cli_writes_only_to_new_external_destination(m5_files, tmp_path, monkeypatch, capsys):
    sales, calendar = m5_files
    output = tmp_path / "private-weekly.csv"
    monkeypatch.setattr("sys.argv", ["m5_adapter", "--sales", str(sales), "--calendar", str(calendar),
                                    "--output", str(output)])
    main()
    assert output.exists()
    assert len(pd.read_csv(output)) == 2080
    assert "no model trained" in capsys.readouterr().out
    with pytest.raises(FileExistsError):
        main()


def test_cli_rejects_output_in_app_repo(m5_files, monkeypatch, tmp_path):
    sales, calendar = m5_files
    forbidden = config.PROJECT_ROOT.parent / "engine_results/normal/forecast.json"
    monkeypatch.setattr("sys.argv", ["m5_adapter", "--sales", str(sales), "--calendar", str(calendar),
                                    "--output", str(forbidden)])
    with pytest.raises(SystemExit, match="2"):
        main()
