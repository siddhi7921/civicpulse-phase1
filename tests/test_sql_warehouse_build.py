"""Tests for the documented SQL-file-driven warehouse build."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from civicpulse.loader import load_month
from civicpulse.warehouse import BUILD_SQL_FILES, build_warehouse, connect


EXPECTED_TABLE_SQL = {
    "dim_subdivision.sql", "dim_category.sql", "dim_calendar.sql",
    "fact_dockets.sql", "fact_feeder_events.sql", "agg_daily_service_metrics.sql",
}


def sample_csv(path: Path) -> None:
    fields = ["DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION", "STATUS",
              "MODE", "CONSUMER_NAME", "CONTACT", "FEEDER", "CONS_CAT"]
    records = [
        {"DOCKET_NO": "SQL-1", "LOGGED_AT": "2025-01-02 09:00:00", "CLOSED_AT": "2025-01-02 10:00:00",
         "NATURE": "NO SUPPLY", "SUBDIVISION": "Nagpur", "STATUS": "CLOSED", "MODE": "CALL",
         "CONSUMER_NAME": "Private Person", "CONTACT": "123456", "FEEDER": "F-1", "CONS_CAT": "RES"},
        {"DOCKET_NO": "SQL-2", "LOGGED_AT": "2025-01-02 09:20:00", "CLOSED_AT": "2025-01-02 10:30:00",
         "NATURE": "NO SUPPLY", "SUBDIVISION": "Nagpur", "STATUS": "CLOSED", "MODE": "APP",
         "CONSUMER_NAME": "Private Person 2", "CONTACT": "987654", "FEEDER": "F-1", "CONS_CAT": "RES"},
    ]
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(records)


def test_sql_files_are_documented_and_cover_warehouse_tables() -> None:
    sql_dir = ROOT / "sql"
    assert sql_dir.is_dir()
    files = {path.name for path in sql_dir.glob("*.sql")}
    assert files == EXPECTED_TABLE_SQL
    assert set(BUILD_SQL_FILES) == EXPECTED_TABLE_SQL
    for path in sorted(sql_dir.glob("*.sql")):
        first_line = path.read_text(encoding="utf-8").splitlines()[0]
        assert first_line.startswith("--")
        assert "Grain:" in first_line and "Sources:" in first_line and "Key columns:" in first_line


def test_ingestion_builds_all_sql_tables_and_rebuild_is_idempotent(tmp_path: Path) -> None:
    source = tmp_path / "2025-01.csv"
    database = tmp_path / "warehouse.duckdb"
    sample_csv(source)
    result = load_month(source, database)
    assert result["status"] == "SUCCESS"

    connection = duckdb.connect(str(database), read_only=True)
    try:
        expected = {
            "dim_subdivision": 2,
            "dim_category": 1,
            "dim_calendar": 1,
            "fact_dockets": 2,
            "fact_feeder_events": 1,
            "daily_service_summary": 1,
        }
        first_counts = {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
                        for table in expected}
        assert first_counts == expected
        assert connection.execute("SELECT count(*) FROM fact_dockets WHERE outage_event_id IS NOT NULL").fetchone()[0] == 2
        assert connection.execute("SELECT count(*) FROM rejects_dockets WHERE raw_payload LIKE '%Private%'").fetchone()[0] == 0
    finally:
        connection.close()

    connection = connect(database)
    try:
        build_warehouse(connection)
    finally:
        connection.close()
    connection = duckdb.connect(str(database), read_only=True)
    try:
        for table, count in expected.items():
            assert connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == count
        assert connection.execute(
            "SELECT count(*) FROM (SELECT docket_id FROM fact_dockets GROUP BY docket_id HAVING count(*) > 1)"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT count(*) FROM (SELECT date_key, subdivision_key, category_key FROM daily_service_summary "
            "GROUP BY ALL HAVING count(*) > 1)"
        ).fetchone()[0] == 0
    finally:
        connection.close()
