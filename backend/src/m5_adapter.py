"""Local, non-commercial M5 Accuracy sales -> existing weekly history schema.

No model fitting, supply generation or writes to accepted app/engine artifacts.
The fixed ID-only sample and Monday window are specified in the Phase 3 contract.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
from pathlib import Path

import pandas as pd

from src import config
from src.data_validation import validate_demand_history

STORES = ("CA_1", "CA_2", "CA_3", "CA_4", "TX_1", "TX_2", "TX_3", "WI_1")
ITEMS = ("FOODS_1_001", "FOODS_1_002", "FOODS_1_003", "FOODS_1_004", "FOODS_1_005")
START = dt.date(2015, 4, 27)
WEEKS = config.N_HISTORY_WEEKS
FIRST_DAY = 1550
LAST_DAY = 1913
SALES_COLUMNS = ("id", "item_id", "dept_id", "cat_id", "store_id", "state_id")
WEEKLY_COLUMNS = ("week_start", "store_id", "sku_id", "units_sold")


class M5InputError(ValueError):
    """An invalid M5 source value, with file, CSV line, column and rule."""


def _error(path: Path, row: int | None, column: str, rule: str) -> M5InputError:
    location = f"row {row}" if row is not None else "header"
    return M5InputError(f"{path.name}: {location}, column {column}: {rule}")


def _calendar_days(calendar_path: Path) -> list[str]:
    if START.weekday() != 0 or LAST_DAY - FIRST_DAY + 1 != WEEKS * 7:
        raise RuntimeError("Invalid fixed Monday-Sunday M5 window")
    first = START
    dates = {first + dt.timedelta(days=n) for n in range(WEEKS * 7)}
    found: dict[dt.date, str] = {}
    day_keys: set[str] = set()
    with calendar_path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        header = reader.fieldnames or []
        if len(header) != len(set(header)) or not {"d", "date"}.issubset(header):
            raise _error(calendar_path, None, "d,date", "required unique columns missing or duplicated")
        for line, row in enumerate(reader, start=2):
            day = row.get("d")
            raw = row.get("date")
            if day is None or raw is None:
                raise _error(calendar_path, line, "d,date", "malformed CSV row")
            if day in day_keys:
                raise _error(calendar_path, line, "d", "duplicate day identifier")
            day_keys.add(day)
            try:
                date = dt.date.fromisoformat(raw)
                if date.isoformat() != raw:
                    raise ValueError()
            except ValueError:
                raise _error(calendar_path, line, "date", "expected ISO YYYY-MM-DD") from None
            if date in dates:
                expected = f"d_{FIRST_DAY + (date - first).days}"
                if day != expected:
                    raise _error(calendar_path, line, "d", f"expected {expected} for {raw}")
                if date in found:
                    raise _error(calendar_path, line, "date", "duplicate date")
                found[date] = day
    if len(found) != len(dates):
        missing = min(dates - set(found))
        raise _error(calendar_path, None, "date", f"missing required calendar day {missing.isoformat()}")
    return [found[first + dt.timedelta(days=n)] for n in range(WEEKS * 7)]


def adapt_m5(sales_path: Path, calendar_path: Path) -> pd.DataFrame:
    """Read only the M5 validation sales file; output exactly 40 x 52 weekly rows.

    File paths are caller-supplied. Any missing/invalid selected daily value,
    calendar day, row or pair fails; nothing is imputed or written by this API.
    """
    sales_path, calendar_path = Path(sales_path), Path(calendar_path)
    if sales_path.name != "sales_train_validation.csv":
        raise _error(sales_path, None, "file", "use sales_train_validation.csv only; evaluation data is excluded")
    days = _calendar_days(calendar_path)
    mapping = {(store, item): (f"S{s:02d}", f"K{k:02d}")
               for s, store in enumerate(STORES, start=1)
               for k, item in enumerate(ITEMS, start=1)}
    weekly = []
    found = set()
    with sales_path.open(newline="", encoding="utf-8-sig") as source:
        reader = csv.reader(source)
        header = next(reader, [])
        if (len(header) != len(set(header)) or tuple(header[:6]) != SALES_COLUMNS
                or any(day not in header for day in days)):
            raise _error(sales_path, None, "id,item_id,store_id,d_*", "missing/duplicate columns or wrong M5 schema")
        day_positions = [header.index(day) for day in days]
        for line, row in enumerate(reader, start=2):
            if len(row) != len(header):
                raise _error(sales_path, line, "CSV row", "row width differs from header")
            key = (row[4], row[1])
            if key not in mapping:
                continue
            if key in found:
                raise _error(sales_path, line, "store_id,item_id", "duplicate selected pair")
            found.add(key)
            store_id, sku_id = mapping[key]
            for week in range(WEEKS):
                values = []
                for n in range(week * 7, (week + 1) * 7):
                    raw = row[day_positions[n]]
                    if not raw or not raw.isascii() or not raw.isdecimal():
                        raise _error(sales_path, line, days[n], "expected nonnegative integer daily observed sales")
                    values.append(int(raw))
                weekly.append(((START + dt.timedelta(weeks=week)).isoformat(),
                               store_id, sku_id, sum(values)))
    if found != set(mapping):
        missing = sorted(set(mapping) - found)
        raise _error(sales_path, None, "store_id,item_id", f"missing selected pairs: {missing}")
    result = pd.DataFrame(weekly, columns=WEEKLY_COLUMNS)
    result = result.sort_values(["store_id", "sku_id", "week_start"]).reset_index(drop=True)
    validate_demand_history(result, {v[0] for v in mapping.values()},
                            {v[1] for v in mapping.values()}).raise_if_invalid()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description="M5 observed sales -> private local weekly CSV (non-commercial)")
    parser.add_argument("--sales", required=True, type=Path, help="Local sales_train_validation.csv")
    parser.add_argument("--calendar", required=True, type=Path, help="Local calendar.csv")
    parser.add_argument("--output", required=True, type=Path, help="New CSV path OUTSIDE this repository")
    args = parser.parse_args()
    output = args.output.resolve()
    if output.is_relative_to(config.PROJECT_ROOT.parent):
        parser.error("Output must be outside the app repository; never write real sales into demo/artifacts")
    if output.exists():
        raise FileExistsError(f"Refusing to overwrite {output}")
    result = adapt_m5(args.sales, args.calendar)
    with output.open("x", encoding="utf-8", newline="") as target:
        result.to_csv(target, index=False)
    print(f"Validated {len(result)} weekly observed-sales rows (40 pairs x 52 weeks).")
    print(f"Local, non-commercial output: {output}; supply NOT sourced from M5; no model trained.")


if __name__ == "__main__":
    main()
