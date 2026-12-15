"""End-to-end tests for the single-month DuckDB loader."""

import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb

from civicpulse.loader import load_month


def test_single_month_load_accounts_for_valid_and_rejected_rows(tmp_path: Path) -> None:
    source = tmp_path / "2025-01.csv"
    database = tmp_path / "warehouse" / "test.duckdb"
    fields = ["DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION",
              "STATUS", "MODE", "FEEDER_ID", "CONS_CAT", "CONSUMER_NAME", "CONTACT"]
    records = [
        {"DOCKET_NO": "D-001", "LOGGED_AT": "2025-01-02 09:00:00", "CLOSED_AT": "2025-01-02 10:30:00",
         "NATURE": "NO SUPPLY", "SUBDIVISION": "Nagpur", "STATUS": "CLOSED", "MODE": "CALL",
         "FEEDER_ID": "F-1", "CONS_CAT": "RES", "CONSUMER_NAME": "Private One", "CONTACT": "111111"},
        {"DOCKET_NO": "", "LOGGED_AT": "2025-01-03 11:00:00", "CLOSED_AT": "", "NATURE": "NO SUPPLY",
         "SUBDIVISION": "Nagpur", "STATUS": "OPEN", "MODE": "APP", "FEEDER_ID": "F-2",
         "CONS_CAT": "RES", "CONSUMER_NAME": "Private Two", "CONTACT": "222222"},
        {"DOCKET_NO": "D-003", "LOGGED_AT": "not-a-date", "CLOSED_AT": "", "NATURE": "NO SUPPLY",
         "SUBDIVISION": "", "STATUS": "PENDING", "MODE": "CALL", "FEEDER_ID": "",
         "CONS_CAT": "COM", "CONSUMER_NAME": "Private Three", "CONTACT": "333333"},
    ]
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)

    outcome = load_month(source, database)
    assert outcome["status"] == "SUCCESS"
    assert (outcome["rows_read"], outcome["rows_loaded"], outcome["rows_set_aside"]) == (3, 1, 2)

    connection = duckdb.connect(str(database), read_only=True)
    try:
        run = connection.execute(
            "SELECT status, rows_read, rows_loaded, rows_set_aside, started_at, finished_at "
            "FROM etl_run_log"
        ).fetchone()
        assert run[:4] == ("SUCCESS", 3, 1, 2)
        assert run[1] == run[2] + run[3]
        assert run[4] is not None and run[5] is not None
        assert connection.execute("SELECT docket_id FROM fact_dockets").fetchall() == [("D-001",)]
        rejected = connection.execute(
            "SELECT reason_code, raw_payload FROM rejects_dockets ORDER BY source_row_number"
        ).fetchall()
        assert [row[0] for row in rejected] == ["ERR_MISSING_DOCKET_ID", "ERR_INVALID_TIMESTAMP"]
        assert all("Private" not in row[1] and "CONTACT" not in row[1] for row in rejected)
        assert connection.execute("SELECT COUNT(*) FROM raw_dockets_stage").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM dim_calendar").fetchone()[0] == 1
    finally:
        connection.close()


def test_checks_role_validator_quarantines_row_without_loading(tmp_path: Path) -> None:
    source = tmp_path / "2025-02.csv"
    source.write_text(
        "DOCKET_NO,LOGGED_AT,NATURE,SUBDIVISION,STATUS\n"
        "D-OK,2025-02-01 10:00:00,NO SUPPLY,Nagpur,OPEN\n"
        "D-CHECK,2025-02-02 10:00:00,NO SUPPLY,Nagpur,OPEN\n",
        encoding="utf-8",
    )
    result = load_month(source, tmp_path / "warehouse.duckdb",
                        validator=lambda row: "ERR_CHECKS_ROLE" if row.get("DOCKET_NO") == "D-CHECK" else None)
    assert (result["rows_read"], result["rows_loaded"], result["rows_set_aside"]) == (2, 1, 1)


def test_empty_logged_at_is_saved_in_rejects_with_source_file(tmp_path: Path) -> None:
    source = tmp_path / "2025-03.csv"
    database = tmp_path / "warehouse" / "test.duckdb"

    source.write_text(
        "DOCKET_NO,LOGGED_AT,NATURE,SUBDIVISION,STATUS\n"
        "D-EMPTY-DATE,,NO SUPPLY,Nagpur,OPEN\n",
        encoding="utf-8",
    )

    outcome = load_month(source, database)

    assert outcome["status"] == "SUCCESS"
    assert (outcome["rows_read"], outcome["rows_loaded"],
            outcome["rows_set_aside"]) == (1, 0, 1)

    connection = duckdb.connect(str(database), read_only=True)
    try:
        rejected = connection.execute(
            "SELECT source_file, reason_code, docket_id, logged_at "
            "FROM rejects_dockets"
        ).fetchone()

        assert rejected == (
            "2025-03.csv",
            "ERR_INVALID_TIMESTAMP",
            "D-EMPTY-DATE",
            None,
        )

        run = connection.execute(
            "SELECT rows_read, rows_loaded, rows_set_aside FROM etl_run_log"
        ).fetchone()

        assert run == (1, 0, 1)
        assert run[0] == run[1] + run[2]
    finally:
        connection.close()