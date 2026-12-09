"""End-to-end PII boundary and clean one-command rebuild tests."""

from __future__ import annotations

import csv
import os
import subprocess
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
BRD_PII_FIELDS = {"CONSUMER_NAME", "CONTACT"}
FORBIDDEN_PII_COLUMNS = BRD_PII_FIELDS | {
    "ADDRESS", "CONSUMER_ADDRESS", "PHONE", "PHONE_NUMBER", "MOBILE",
    "MOBILE_NUMBER", "EMAIL", "EMAIL_ADDRESS", "CUSTOMER_NAME",
    "CUSTOMER_ADDRESS", "CUSTOMER_ID", "CONSUMER_ID",
}
FAKE_PII_VALUES = ("Asha Example", "5558675309", "42 Privacy Lane")


def _write_raw_fixture(raw_dir: Path) -> None:
    raw_dir.mkdir(parents=True)
    columns = [
        "DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION",
        "STATUS", "MODE", "FEEDER", "CONS_CAT", "CONSUMER_NAME", "CONTACT", "ADDRESS",
    ]
    records = [
        {"DOCKET_NO": "PRIV-OK", "LOGGED_AT": "2025-01-02 09:00:00",
         "CLOSED_AT": "2025-01-02 10:00:00", "NATURE": "NO SUPPLY",
         "SUBDIVISION": "Nagpur", "STATUS": "CLOSED", "MODE": "CALL",
         "FEEDER": "F-1", "CONS_CAT": "RES", "CONSUMER_NAME": FAKE_PII_VALUES[0],
         "CONTACT": FAKE_PII_VALUES[1], "ADDRESS": FAKE_PII_VALUES[2]},
        # Invalid row exercises rejects_dockets after PII is removed.
        {"DOCKET_NO": "", "LOGGED_AT": "2025-01-03 09:00:00", "CLOSED_AT": "",
         "NATURE": "NO SUPPLY", "SUBDIVISION": "Nagpur", "STATUS": "OPEN",
         "MODE": "APP", "FEEDER": "", "CONS_CAT": "RES",
         "CONSUMER_NAME": FAKE_PII_VALUES[0], "CONTACT": FAKE_PII_VALUES[1],
         "ADDRESS": FAKE_PII_VALUES[2]},
    ]
    with (raw_dir / "2025-01.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(records)


def test_clean_one_command_rebuild_strips_pii_from_all_outputs(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw"
    _write_raw_fixture(raw_dir)
    database = tmp_path / "warehouse" / "civicpulse.duckdb"
    database.parent.mkdir(parents=True)
    # Explicitly verify the rebuild starts with no existing database file.
    database.unlink(missing_ok=True)

    result = subprocess.run(
        [sys.executable, str(ROOT / "pipeline.py"), "--raw-dir", str(raw_dir), "--database", str(database)],
        cwd=ROOT, text=True, capture_output=True, check=False,
        env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
    )
    assert result.returncode == 0, f"stdout:\n{result.stdout}\nstderr:\n{result.stderr}"
    assert "All pipeline steps completed." in result.stdout
    assert database.is_file()

    connection = duckdb.connect(str(database), read_only=True)
    try:
        tables = connection.execute(
            "SELECT table_name, table_type FROM information_schema.tables "
            "WHERE table_schema = 'main' ORDER BY table_name"
        ).fetchall()
        actual_names = {name for name, _ in tables}
        expected = {
            "raw_dockets_stage", "rejects_dockets", "etl_run_log", "dim_subdivision",
            "dim_category", "dim_calendar", "fact_dockets", "fact_feeder_events",
            "daily_service_summary", "dim_geography", "dim_fault_category",
        }
        assert expected.issubset(actual_names)
        for table in ("raw_dockets_stage", "dim_subdivision", "dim_category", "dim_calendar",
                      "fact_dockets", "fact_feeder_events", "daily_service_summary", "etl_run_log"):
            assert connection.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] > 0
        assert connection.execute("SELECT rows_read, rows_loaded, rows_set_aside FROM etl_run_log WHERE status='SUCCESS'").fetchone() == (2, 1, 1)

        # Inspect PRAGMA schemas and every persisted textual value for every base
        # table and view, including quarantine payloads and audit rows.
        for table_name, _ in tables:
            columns = connection.execute(f"PRAGMA table_info('{table_name}')").fetchall()
            column_names = {str(column[1]).upper() for column in columns}
            assert not (column_names & FORBIDDEN_PII_COLUMNS), f"PII column in {table_name}: {column_names & FORBIDDEN_PII_COLUMNS}"
            for column in columns:
                column_name, column_type = str(column[1]), str(column[2]).upper()
                if "CHAR" in column_type or "STRING" in column_type or "TEXT" in column_type or "VARCHAR" in column_type:
                    quoted = column_name.replace('"', '""')
                    for value in FAKE_PII_VALUES:
                        found = connection.execute(
                            f'SELECT COUNT(*) FROM "{table_name}" WHERE "{quoted}" LIKE ?',
                            [f"%{value}%"],
                        ).fetchone()[0]
                        assert found == 0, f"PII value persisted in {table_name}.{column_name}"
    finally:
        connection.close()

    # Fake values exist only in the temporary raw source fixture. Dashboard,
    # SQL, and export-facing source files contain no raw sample values or PII columns.
    for path in [ROOT / "src/civicpulse/dashboard.py", *sorted((ROOT / "sql").glob("*.sql"))]:
        text = path.read_text(encoding="utf-8").lower()
        for value in FAKE_PII_VALUES:
            assert value.lower() not in text
        for field in FORBIDDEN_PII_COLUMNS:
            assert field.lower() not in text

    raw_text = (raw_dir / "2025-01.csv").read_text(encoding="utf-8")
    assert all(value in raw_text for value in FAKE_PII_VALUES)
