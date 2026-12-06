"""Idempotent DuckDB schema and transaction helpers for the CivicPulse warehouse."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "warehouse" / "civicpulse.duckdb"

DDL = """
CREATE TABLE IF NOT EXISTS raw_dockets_stage (
 docket_id VARCHAR PRIMARY KEY, logged_at TIMESTAMP NOT NULL, closed_at TIMESTAMP,
 nature VARCHAR NOT NULL, subdivision VARCHAR NOT NULL, status VARCHAR NOT NULL,
 mode VARCHAR, feeder_id VARCHAR, cons_cat VARCHAR, month_key INTEGER NOT NULL,
 source_file VARCHAR NOT NULL, source_row_number BIGINT NOT NULL, file_checksum VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS rejects_dockets (
 reject_id UUID PRIMARY KEY, source_file VARCHAR NOT NULL, source_row_number BIGINT NOT NULL,
 file_checksum VARCHAR NOT NULL, docket_id VARCHAR, logged_at TIMESTAMP, nature VARCHAR,
 subdivision VARCHAR, status VARCHAR, mode VARCHAR, feeder_id VARCHAR,
 reason_code VARCHAR NOT NULL, reason_detail VARCHAR, set_aside_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS etl_run_log (
 run_id UUID PRIMARY KEY, source_file VARCHAR NOT NULL, month_key INTEGER,
 file_checksum VARCHAR NOT NULL, rows_read BIGINT NOT NULL, rows_loaded BIGINT NOT NULL,
 rows_set_aside BIGINT NOT NULL, duration_seconds DOUBLE NOT NULL,
 status VARCHAR NOT NULL, loaded_at TIMESTAMP NOT NULL, error_summary VARCHAR
);
CREATE TABLE IF NOT EXISTS dim_subdivision (
 subdivision_key BIGINT PRIMARY KEY, subdivision_name VARCHAR NOT NULL,
 area_type VARCHAR NOT NULL, is_allocated BOOLEAN NOT NULL,
 valid_from DATE NOT NULL, valid_to DATE
);
CREATE TABLE IF NOT EXISTS dim_category (
 category_key BIGINT PRIMARY KEY, nature VARCHAR NOT NULL, is_in_scope BOOLEAN NOT NULL,
 urban_sla_hours DECIMAL(8,2), rural_sla_hours DECIMAL(8,2), target_source VARCHAR,
 valid_from DATE NOT NULL, valid_to DATE
);
CREATE TABLE IF NOT EXISTS dim_calendar (
 date_key INTEGER PRIMARY KEY, full_date DATE UNIQUE NOT NULL, year SMALLINT NOT NULL,
 month SMALLINT NOT NULL, week_ending DATE NOT NULL
);
CREATE TABLE IF NOT EXISTS fact_dockets (
 docket_id VARCHAR PRIMARY KEY, date_key INTEGER NOT NULL, subdivision_key BIGINT NOT NULL,
 category_key BIGINT NOT NULL, feeder_id VARCHAR, outage_event_id UUID, cons_cat VARCHAR,
 logged_at TIMESTAMP NOT NULL, closed_at TIMESTAMP, resolution_hours DECIMAL(12,4),
 sla_target_hours DECIMAL(8,2), is_sla_breach BOOLEAN, is_planned_shutdown BOOLEAN NOT NULL,
 source_file VARCHAR NOT NULL, source_row_number BIGINT NOT NULL, file_checksum VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS fact_feeder_events (
 outage_event_id UUID PRIMARY KEY, date_key INTEGER NOT NULL, subdivision_key BIGINT NOT NULL,
 feeder_id VARCHAR NOT NULL, event_start_at TIMESTAMP NOT NULL, event_restored_at TIMESTAMP,
 docket_count BIGINT NOT NULL, event_duration_hours DECIMAL(12,4), sla_target_hours DECIMAL(8,2),
 is_sla_breach BOOLEAN, is_planned_shutdown BOOLEAN NOT NULL, grouping_rule_version VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS daily_service_summary (
 date_key INTEGER NOT NULL, subdivision_key BIGINT NOT NULL, category_key BIGINT NOT NULL,
 dockets_opened BIGINT NOT NULL, dockets_closed BIGINT NOT NULL,
 open_backlog_eod BIGINT NOT NULL, built_at TIMESTAMP NOT NULL,
 PRIMARY KEY(date_key, subdivision_key, category_key)
);
"""


def initialize(database_path: str | Path | None = None) -> None:
    import duckdb
    path = Path(database_path) if database_path else DEFAULT_DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(DDL)
    finally:
        connection.close()


def has_input(database_path: str | Path, month_key: int, checksum: str) -> bool:
    import duckdb
    connection = duckdb.connect(str(database_path))
    try:
        return bool(connection.execute(
            "SELECT EXISTS(SELECT 1 FROM etl_run_log WHERE month_key=? AND file_checksum=? AND status='SUCCESS')",
            [month_key, checksum]).fetchone()[0])
    finally:
        connection.close()


def replace_month(database_path: str | Path, month_key: int,
                  source_file: str, stage: pd.DataFrame, rejects: pd.DataFrame) -> None:
    """Replace a month's staged rows and rejects atomically, preserving other months."""
    import duckdb
    connection = duckdb.connect(str(database_path))
    try:
        connection.execute("BEGIN TRANSACTION")
        connection.execute("DELETE FROM raw_dockets_stage WHERE month_key=?", [month_key])
        # Remove rejects from prior versions of the same reporting month, even if
        # the caller's filename changed; run history is retained for audit.
        connection.execute("""DELETE FROM rejects_dockets
            WHERE source_file=? OR file_checksum IN (
                SELECT file_checksum FROM etl_run_log WHERE month_key=?
            )""", [source_file, month_key])
        if not stage.empty:
            connection.register("incoming_stage", stage)
            connection.execute("INSERT INTO raw_dockets_stage SELECT * FROM incoming_stage")
            connection.unregister("incoming_stage")
        if not rejects.empty:
            connection.register("incoming_rejects", rejects)
            connection.execute("""INSERT INTO rejects_dockets SELECT CAST(reject_id AS UUID),
                source_file, source_row_number, file_checksum, docket_id, logged_at, nature,
                subdivision, status, mode, feeder_id, reason_code, reason_detail, set_aside_at
                FROM incoming_rejects""")
            connection.unregister("incoming_rejects")
        connection.execute("COMMIT")
    except Exception:
        connection.execute("ROLLBACK")
        raise
    finally:
        connection.close()


def record_run(database_path: str | Path, result: dict[str, Any], duration: float) -> None:
    import duckdb
    from datetime import datetime
    connection = duckdb.connect(str(database_path))
    try:
        connection.execute("""INSERT INTO etl_run_log
            (run_id, source_file, month_key, file_checksum, rows_read, rows_loaded,
             rows_set_aside, duration_seconds, status, loaded_at, error_summary)
            VALUES (CAST(? AS UUID), ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [result["run_id"], result["source_file"], result.get("month_key"),
             result["file_checksum"], result["rows_read"], result["rows_loaded"],
             result["rows_set_aside"], max(0.0, duration), result["status"], datetime.now(),
             result.get("error_summary")])
    finally:
        connection.close()


def run() -> None:
    """Initialize schema; loader handles monthly data insertion."""
    initialize()
