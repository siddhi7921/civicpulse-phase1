
"""Repeat-load test for CivicPulse monthly DuckDB ingestion."""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb

from civicpulse.loader import load_month


def test_same_month_loaded_twice_keeps_row_counts_unchanged(
    tmp_path: Path,
) -> None:
    # 1. Create a temporary monthly CSV file
    source = tmp_path / "2025-01.csv"
    database = tmp_path / "warehouse" / "test_repeat.duckdb"

    fields = [
        "DOCKET_NO",
        "LOGGED_AT",
        "CLOSED_AT",
        "NATURE",
        "SUBDIVISION",
        "STATUS",
        "MODE",
        "FEEDER_ID",
        "CONS_CAT",
        "CONSUMER_NAME",
        "CONTACT",
    ]

    records = [
        {
            "DOCKET_NO": "D-REPEAT-001",
            "LOGGED_AT": "2025-01-02 09:00:00",
            "CLOSED_AT": "2025-01-02 10:30:00",
            "NATURE": "NO SUPPLY",
            "SUBDIVISION": "Nagpur",
            "STATUS": "CLOSED",
            "MODE": "CALL",
            "FEEDER_ID": "F-1",
            "CONS_CAT": "RES",
            "CONSUMER_NAME": "Test Consumer",
            "CONTACT": "111111",
        },
        {
            "DOCKET_NO": "",
            "LOGGED_AT": "2025-01-03 11:00:00",
            "CLOSED_AT": "",
            "NATURE": "NO SUPPLY",
            "SUBDIVISION": "Nagpur",
            "STATUS": "OPEN",
            "MODE": "APP",
            "FEEDER_ID": "F-2",
            "CONS_CAT": "RES",
            "CONSUMER_NAME": "Test Consumer Two",
            "CONTACT": "222222",
        },
    ]

    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    # 2. Load the month for the first time
    first_result = load_month(source, database)
    assert first_result["status"] == "SUCCESS"

    # 3. Record warehouse row counts after the first load
    tables = [
        "raw_dockets_stage",
        "fact_dockets",
        "rejects_dockets",
        "dim_calendar",
    ]

    connection = duckdb.connect(str(database), read_only=True)
    try:
        first_counts = {
            table: connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }
    finally:
        connection.close()

    # 4. Load the exact same monthly file again
    second_result = load_month(source, database)
    assert second_result["status"] == "SUCCESS"

    # 5. Record warehouse row counts after the second load
    connection = duckdb.connect(str(database), read_only=True)
    try:
        second_counts = {
            table: connection.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0]
            for table in tables
        }
    finally:
        connection.close()

    # 6. Print both sets of row counts
    print("\nFirst load row counts:", first_counts)
    print("Second load row counts:", second_counts)

    # 7. Confirm that loading the same month creates no extra rows
    assert first_counts == second_counts, (
        f"Duplicate rows detected! "
        f"First load: {first_counts}, "
        f"Second load: {second_counts}"
    )
