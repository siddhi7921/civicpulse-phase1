"""End-to-end tests for shuffled, repeatable monthly batch ingestion."""

import csv
import random
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb

from civicpulse.loader import load_batch


FIELDS = ["DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION", "STATUS", "MODE", "FEEDER_ID", "CONS_CAT"]


def write_month(path: Path, month: int, docket_id: str, *, closed_at: str = "", status: str = "OPEN") -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow({
            "DOCKET_NO": docket_id,
            "LOGGED_AT": f"2025-{month:02d}-05 09:00:00",
            "CLOSED_AT": closed_at,
            "NATURE": "NO SUPPLY",
            "SUBDIVISION": "Nagpur",
            "STATUS": status,
            "MODE": "CALL",
            "FEEDER_ID": "F-1",
            "CONS_CAT": "RES",
        })


def query(database: Path, sql: str):
    connection = duckdb.connect(str(database), read_only=True)
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def test_12_month_shuffled_load_and_rerun_are_idempotent(tmp_path: Path) -> None:
    raw = tmp_path / "raw"
    raw.mkdir()
    database = tmp_path / "warehouse.duckdb"
    files = []
    for month in range(1, 13):
        path = raw / f"2025-{month:02d}.csv"
        write_month(path, month, f"D-{month:02d}")
        files.append(path)

    first_order = list(reversed(files))
    first = load_batch(first_order, database)
    assert len(first) == 12
    assert all(result["status"] == "SUCCESS" for result in first)
    assert all((result["rows_read"], result["rows_loaded"], result["rows_set_aside"]) == (1, 1, 0) for result in first)
    assert query(database, "SELECT COUNT(*), COUNT(DISTINCT docket_id) FROM fact_dockets") == [(12, 12)]
    assert query(database, "SELECT COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS'")[0][0] == 12
    assert query(database, "SELECT COUNT(*) FROM dim_subdivision")[0][0] == 2
    assert query(database, "SELECT COUNT(*) FROM dim_category")[0][0] == 1

    second_order = files.copy()
    random.Random(2025).shuffle(second_order)
    second = load_batch(second_order, database)
    assert all(result["status"] == "SUCCESS" for result in second)
    assert query(database, "SELECT COUNT(*), COUNT(DISTINCT docket_id) FROM fact_dockets") == [(12, 12)]
    assert query(database, "SELECT COUNT(*) FROM dim_calendar")[0][0] == 12
    assert query(database, "SELECT COUNT(*) FROM etl_run_log")[0][0] == 24
    assert query(database, "SELECT COUNT(*) FROM dim_subdivision")[0][0] == 2
    assert query(database, "SELECT COUNT(*) FROM dim_category")[0][0] == 1


def test_cross_file_updates_select_latest_event_without_duplicate_docket(tmp_path: Path) -> None:
    database = tmp_path / "warehouse.duckdb"
    older = tmp_path / "2025-01.csv"
    newer = tmp_path / "2025-02.csv"
    write_month(older, 1, "D-OVERLAP", status="OPEN")
    write_month(newer, 2, "D-OVERLAP", closed_at="2025-02-05 11:00:00", status="CLOSED")

    assert all(item["status"] == "SUCCESS" for item in load_batch([newer, older], database))
    fact = query(database, "SELECT COUNT(*), COUNT(DISTINCT docket_id), status FROM fact_dockets JOIN raw_dockets_stage USING (docket_id) GROUP BY status")
    assert fact == [(1, 1, "CLOSED")]
    assert query(database, "SELECT COUNT(*), COUNT(DISTINCT docket_id) FROM raw_dockets_stage") == [(1, 1)]
    assert query(database, "SELECT rows_read, rows_loaded, rows_set_aside FROM etl_run_log ORDER BY source_file") == [(1, 1, 0), (1, 1, 0)]


def test_corrupt_batch_file_is_audited_and_does_not_undo_committed_file(tmp_path: Path) -> None:
    good = tmp_path / "2025-01.csv"
    bad = tmp_path / "2025-02.csv"
    database = tmp_path / "warehouse.duckdb"
    write_month(good, 1, "D-GOOD")
    bad.write_text("\"unterminated header\n", encoding="utf-8")

    outcomes = load_batch([good, bad], database)
    assert [item["status"] for item in outcomes] == ["SUCCESS", "FAILED"]
    assert query(database, "SELECT COUNT(*) FROM fact_dockets")[0][0] == 1
    audit = query(database, "SELECT source_file, status FROM etl_run_log ORDER BY source_file")
    assert audit == [("2025-01.csv", "SUCCESS"), ("2025-02.csv", "FAILED")]
