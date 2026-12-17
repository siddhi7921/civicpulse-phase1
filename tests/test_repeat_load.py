
"""Tests that loading the same monthly CSV twice does not duplicate rows."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import duckdb

from civicpulse.loader import load_month


def test_loading_same_month_twice_does_not_duplicate_rows(tmp_path: Path) -> None:
    source = tmp_path / "2025-01.csv"
    database = tmp_path / "warehouse" / "test.duckdb"

    source.write_text(
        "DOCKET_NO,LOGGED_AT,CLOSED_AT,NATURE,SUBDIVISION,STATUS\n"
        "D-001,2025-01-02 09:00:00,2025-01-02 10:30:00,"
        "NO SUPPLY,Nagpur,CLOSED\n",
        encoding="utf-8",
    )

    first_result = load_month(source, database)

    assert first_result["status"] == "SUCCESS"
    assert first_result["rows_loaded"] == 1

    tables = [
        "raw_dockets_stage",
        "rejects_dockets",
        "fact_dockets",
        "dim_calendar",
    ]

    def get_row_counts() -> dict[str, int]:
        connection = duckdb.connect(str(database), read_only=True)
        try:
            return {
                table: connection.execute(
                    f"SELECT COUNT(*) FROM {table}"
                ).fetchone()[0]
                for table in tables
            }
        finally:
            connection.close()

    first_counts = get_row_counts()

    second_result = load_month(source, database)

    assert second_result["status"] == "SUCCESS"
    assert second_result["rows_loaded"] == 1

    second_counts = get_row_counts()

    assert second_counts == first_counts
    assert first_counts["raw_dockets_stage"] == 1
    assert first_counts["rejects_dockets"] == 0
    assert first_counts["fact_dockets"] == 1
    assert first_counts["dim_calendar"] == 1

    connection = duckdb.connect(str(database), read_only=True)
    try:
        run_count = connection.execute(
            "SELECT COUNT(*) FROM etl_run_log"
        ).fetchone()[0]
        assert run_count == 1
    finally:
        connection.close()
