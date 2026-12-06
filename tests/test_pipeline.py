"""Unit coverage for PII safety, row checks, idempotency, and CLI behavior."""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import pipeline
from civicpulse import checks, loader, warehouse


@pytest.fixture
def input_csv(tmp_path: Path) -> Path:
    path = tmp_path / "dockets_2025_11.csv"
    # Synthetic values only; intentionally no consumer identifiers or contact data.
    path.write_text(
        "DOCKET_NO,LOGGED_AT,CLOSED_AT,NATURE,SUBDIVISION,STATUS,MODE,CONSUMER_NAME,CONTACT,FEEDER,CONS_CAT\n"
        "D-1,01-11-2025 09:00,01-11-2025 10:00,No Supply,,CLOSED,Call Centre,synthetic,synthetic,F-1,RES\n"
        "D-1,2025-11-01T09:10:00,,NO SUPPLY,Sub A,OPEN,Mobile App,synthetic,synthetic,F-1,RES\n"
        "D-2,not-a-date,,VOLTAGE,Sub A,OPEN,Call Centre,synthetic,synthetic,,COM\n"
        "D-3,2025-11-03 10:00,,TEST,Sub A,OPEN,Call Centre,synthetic,synthetic,,RES\n",
        encoding="utf-8",
    )
    return path


def test_pandera_contract_uses_pandas_backend() -> None:
    assert checks.STAGE_SCHEMA.strict is True
    assert "docket_id" in checks.STAGE_SCHEMA.columns


def test_row_checks_reconcile_and_dedupe(input_csv: Path) -> None:
    frame = loader._read_pii_free(input_csv)
    assert "CONSUMER_NAME" not in frame.columns and "CONTACT" not in frame.columns
    stage, rejects = checks.classify_rows(frame, source_file=input_csv.name, checksum="a" * 64)
    assert len(stage) == 1
    assert len(rejects) == 3
    assert set(rejects.reason_code) == {
        "EXCL_DUPLICATE_CHANNEL", "ERR_INVALID_TIMESTAMP", "EXCL_TEST_RECORD"
    }
    assert len(stage) + len(rejects) == len(frame)
    assert stage.iloc[0].subdivision == "Unallocated"
    assert stage.iloc[0].closed_at == pd.Timestamp("2025-11-01 10:00")
    assert not ({"CONSUMER_NAME", "CONTACT"} & set(stage.columns))


def test_single_month_load_is_idempotent(input_csv: Path, tmp_path: Path) -> None:
    db = tmp_path / "warehouse.duckdb"
    staging = tmp_path / "staging"
    first = loader.load_month(input_csv, database_path=db, staging_dir=staging)
    second = loader.load_month(input_csv, database_path=db, staging_dir=staging)
    assert first["status"] == "SUCCESS"
    assert second["status"] == "NO_OP"
    con = duckdb.connect(str(db), read_only=True)
    try:
        assert con.execute("SELECT count(*) FROM raw_dockets_stage").fetchone()[0] == 1
        assert con.execute("SELECT count(*) FROM etl_run_log").fetchone()[0] == 2
        assert con.execute("SELECT count(*) FROM rejects_dockets").fetchone()[0] == 3
        columns = {row[0] for row in con.execute("DESCRIBE raw_dockets_stage").fetchall()}
        assert not ({"CONSUMER_NAME", "CONTACT"} & columns)
    finally:
        con.close()


def test_schema_initialization_is_repeatable(tmp_path: Path) -> None:
    db = tmp_path / "warehouse.duckdb"
    warehouse.initialize(db)
    warehouse.initialize(db)
    con = duckdb.connect(str(db), read_only=True)
    try:
        tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
        assert {"raw_dockets_stage", "rejects_dockets", "etl_run_log", "dim_calendar",
                "dim_category", "dim_subdivision", "fact_dockets", "fact_feeder_events",
                "daily_service_summary"} <= tables
    finally:
        con.close()


def test_cli_accepts_month_argument(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(loader, "run", lambda month: [{"rows_loaded": 2, "rows_set_aside": 1}])
    assert pipeline.main(["--month", "2025_11"]) == 0


def test_subdivision_allowlist_is_configurable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CIVICPULSE_SUBDIVISIONS", "Sub A")
    frame = pd.DataFrame([{"DOCKET_NO": "X", "LOGGED_AT": "2025-11-01 09:00",
                           "CLOSED_AT": "", "NATURE": "VOLTAGE", "SUBDIVISION": "Other",
                           "STATUS": "OPEN"}])
    stage, rejects = checks.classify_rows(frame, source_file="x.csv", checksum="b" * 64)
    assert stage.empty
    assert rejects.iloc[0].reason_code == "ERR_UNKNOWN_SUBDIVISION"
