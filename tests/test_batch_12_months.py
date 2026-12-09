"""End-to-end tests for ordered, idempotent twelve-month batch loading."""

from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from civicpulse.loader import main as loader_main

FIELDS = [
    "DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION", "STATUS",
    "MODE", "CONSUMER_NAME", "CONTACT", "FEEDER", "CONS_CAT",
]


def make_monthly_files(directory: Path) -> list[Path]:
    directory.mkdir(parents=True)
    files = []
    for month in range(1, 13):
        path = directory / f"2025-{month:02d}.csv"
        row = {
            "DOCKET_NO": f"D-{month:03d}",
            "LOGGED_AT": f"2025-{month:02d}-05 09:00:00",
            "CLOSED_AT": f"2025-{month:02d}-05 10:00:00",
            "NATURE": f"FAULT {month:02d}",
            "SUBDIVISION": f"Subdivision {month:02d}",
            "STATUS": "CLOSED",
            "MODE": "CALL",
            "CONSUMER_NAME": f"private name {month}",
            "CONTACT": f"private contact {month}",
            "FEEDER": f"F-{month:02d}",
            "CONS_CAT": "RES",
        }
        with path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerow(row)
        files.append(path)
    return files


def invoke_loader(input_dir: Path, database: Path, *options: str, capsys) -> list[dict]:
    result = loader_main(["--input-dir", str(input_dir), "--database", str(database), *options])
    assert result == 0
    return json.loads(capsys.readouterr().out)


def counts(database: Path) -> dict[str, int]:
    connection = duckdb.connect(str(database), read_only=True)
    try:
        names = ("fact_dockets", "dim_geography", "dim_fault_category", "dim_calendar")
        return {name: connection.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] for name in names}
    finally:
        connection.close()


def test_batch_12_month_start_full_reverse_and_no_duplicate_keys(tmp_path: Path, capsys, monkeypatch) -> None:
    raw = tmp_path / "raw"
    make_monthly_files(raw)

    # Step 1: the standalone discovery script prints all 12 monthly identifiers.
    import runpy
    monkeypatch.setattr(sys, "argv", ["list_monthly_files.py", "--input-dir", str(raw)])
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(ROOT / "scripts" / "list_monthly_files.py"), run_name="__main__")
    assert exit_info.value.code == 0
    listing = capsys.readouterr().out
    assert "Count: 12" in listing
    assert all(f"2025-{month:02d}" in listing for month in range(1, 13))

    forward_db = tmp_path / "forward.duckdb"
    first_two = invoke_loader(raw, forward_db, "--limit", "2", capsys=capsys)
    assert len(first_two) == 2
    connection = duckdb.connect(str(forward_db), read_only=True)
    try:
        active = connection.execute(
            "SELECT month_key, COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS' GROUP BY month_key ORDER BY month_key"
        ).fetchall()
        assert active == [(202501, 1), (202502, 1)]
        assert connection.execute(
            "SELECT COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS' AND rows_read = rows_loaded + rows_set_aside"
        ).fetchone()[0] == 2
    finally:
        connection.close()

    # Step 2: loading all files adds the remaining months and maintains one success per month.
    full = invoke_loader(raw, forward_db, capsys=capsys)
    assert len(full) == 12
    connection = duckdb.connect(str(forward_db), read_only=True)
    try:
        assert connection.execute("SELECT COUNT(*) FROM fact_dockets").fetchone()[0] == 12
        assert connection.execute("SELECT COUNT(DISTINCT month_key) FROM etl_run_log WHERE status = 'SUCCESS'").fetchone()[0] == 12
        assert connection.execute("SELECT COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS'").fetchone()[0] == 12
        assert connection.execute(
            "SELECT COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS' AND rows_read <> rows_loaded + rows_set_aside"
        ).fetchone()[0] == 0
        assert connection.execute(
            "SELECT COUNT(*) FROM rejects_dockets WHERE raw_payload LIKE '%private%'"
        ).fetchone()[0] == 0
    finally:
        connection.close()

    # Step 3: reverse order on a fresh database yields identical dimension/fact counts.
    reverse_db = tmp_path / "reverse.duckdb"
    reverse = invoke_loader(raw, reverse_db, "--order", "reverse", capsys=capsys)
    assert len(reverse) == 12
    assert counts(forward_db) == counts(reverse_db)

    # Step 4: the docket primary key and upsert behavior prevent duplicate fact keys.
    connection = duckdb.connect(str(reverse_db), read_only=True)
    try:
        duplicates = connection.execute(
            "SELECT docket_id, COUNT(*) FROM fact_dockets GROUP BY docket_id HAVING COUNT(*) > 1"
        ).fetchall()
        assert duplicates == []
    finally:
        connection.close()


def test_successful_reload_replaces_month_active_log_and_is_idempotent(tmp_path: Path) -> None:
    from civicpulse.loader import load_month

    raw = tmp_path / "2025-01.csv"
    with raw.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerow({"DOCKET_NO": "D-001", "LOGGED_AT": "2025-01-05 09:00:00",
                         "CLOSED_AT": "2025-01-05 10:00:00", "NATURE": "NO SUPPLY",
                         "SUBDIVISION": "Nagpur", "STATUS": "CLOSED", "MODE": "CALL",
                         "CONSUMER_NAME": "private", "CONTACT": "secret", "FEEDER": "F-1", "CONS_CAT": "RES"})
    database = tmp_path / "reload.duckdb"
    load_month(raw, database)
    load_month(raw, database)
    connection = duckdb.connect(str(database), read_only=True)
    try:
        assert connection.execute("SELECT COUNT(*) FROM fact_dockets").fetchone()[0] == 1
        assert connection.execute("SELECT COUNT(*) FROM etl_run_log WHERE status = 'SUCCESS'").fetchone()[0] == 1
    finally:
        connection.close()
