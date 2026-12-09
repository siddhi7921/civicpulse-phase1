"""DuckDB warehouse schema and connection helpers."""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

logger = logging.getLogger(__name__)

DEFAULT_DATABASE = Path(__file__).resolve().parents[2] / "data" / "warehouse" / "civicpulse.duckdb"


SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS raw_dockets_stage (
    docket_id VARCHAR PRIMARY KEY,
    logged_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    nature VARCHAR NOT NULL,
    subdivision VARCHAR NOT NULL,
    status VARCHAR NOT NULL,
    mode VARCHAR,
    feeder_id VARCHAR,
    cons_cat VARCHAR,
    month_key INTEGER NOT NULL,
    source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL,
    file_checksum VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS rejects_dockets (
    reject_id UUID PRIMARY KEY,
    run_id UUID NOT NULL,
    source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL,
    file_checksum VARCHAR NOT NULL,
    docket_id VARCHAR,
    logged_at TIMESTAMP,
    nature VARCHAR,
    subdivision VARCHAR,
    status VARCHAR,
    mode VARCHAR,
    feeder_id VARCHAR,
    reason_code VARCHAR NOT NULL,
    reason_detail VARCHAR,
    raw_payload VARCHAR NOT NULL,
    rejected_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id UUID PRIMARY KEY,
    source_file VARCHAR NOT NULL,
    month_key INTEGER,
    file_checksum VARCHAR NOT NULL,
    started_at TIMESTAMP NOT NULL,
    finished_at TIMESTAMP NOT NULL,
    status VARCHAR NOT NULL,
    rows_read BIGINT NOT NULL,
    rows_loaded BIGINT NOT NULL,
    rows_set_aside BIGINT NOT NULL,
    error_message VARCHAR,
    duration_seconds DOUBLE NOT NULL,
    loaded_at TIMESTAMP NOT NULL,
    error_summary VARCHAR
);

CREATE TABLE IF NOT EXISTS dim_subdivision (
    subdivision_key BIGINT PRIMARY KEY,
    subdivision_name VARCHAR NOT NULL UNIQUE,
    area_type VARCHAR NOT NULL,
    is_allocated BOOLEAN NOT NULL,
    valid_from DATE NOT NULL,
    valid_to DATE
);

CREATE TABLE IF NOT EXISTS dim_category (
    category_key BIGINT PRIMARY KEY,
    nature VARCHAR NOT NULL UNIQUE,
    is_in_scope BOOLEAN NOT NULL,
    urban_sla_hours DECIMAL(8,2),
    rural_sla_hours DECIMAL(8,2),
    target_source VARCHAR,
    valid_from DATE NOT NULL,
    valid_to DATE
);

CREATE TABLE IF NOT EXISTS dim_calendar (
    date_key INTEGER PRIMARY KEY,
    full_date DATE NOT NULL UNIQUE,
    year SMALLINT NOT NULL,
    month SMALLINT NOT NULL,
    week_ending DATE NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_dockets (
    docket_id VARCHAR PRIMARY KEY,
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    category_key BIGINT NOT NULL,
    feeder_id VARCHAR,
    outage_event_id UUID,
    cons_cat VARCHAR,
    logged_at TIMESTAMP NOT NULL,
    closed_at TIMESTAMP,
    resolution_hours DECIMAL(12,4),
    sla_target_hours DECIMAL(8,2),
    is_sla_breach BOOLEAN,
    is_planned_shutdown BOOLEAN NOT NULL,
    source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL,
    file_checksum VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS fact_feeder_events (
    outage_event_id UUID PRIMARY KEY,
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    feeder_id VARCHAR NOT NULL,
    event_start_at TIMESTAMP NOT NULL,
    event_restored_at TIMESTAMP,
    docket_count BIGINT NOT NULL,
    event_duration_hours DECIMAL(12,4),
    sla_target_hours DECIMAL(8,2),
    is_sla_breach BOOLEAN,
    is_planned_shutdown BOOLEAN NOT NULL,
    grouping_rule_version VARCHAR NOT NULL
);

CREATE TABLE IF NOT EXISTS daily_service_summary (
    date_key INTEGER NOT NULL,
    subdivision_key BIGINT NOT NULL,
    category_key BIGINT NOT NULL,
    dockets_opened BIGINT NOT NULL,
    dockets_closed BIGINT NOT NULL,
    open_backlog_eod BIGINT NOT NULL,
    built_at TIMESTAMP NOT NULL,
    PRIMARY KEY (date_key, subdivision_key, category_key)
);

-- Friendly aliases used by the Loader/Warehouse role terminology. The design
-- contract retains the canonical dim_subdivision and dim_category tables.
CREATE VIEW IF NOT EXISTS dim_geography AS
    SELECT subdivision_key AS geography_key, subdivision_name AS geography_name,
           area_type, is_allocated, valid_from, valid_to FROM dim_subdivision;
CREATE VIEW IF NOT EXISTS dim_fault_category AS
    SELECT category_key AS fault_category_key, nature AS fault_category,
           is_in_scope, urban_sla_hours, rural_sla_hours, target_source,
           valid_from, valid_to FROM dim_category;
"""


def connect(database_path: str | Path | None = None) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB database, creating its parent directory and schema."""
    path = Path(database_path) if database_path is not None else DEFAULT_DATABASE
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(SCHEMA_DDL)
        connection.execute(
            "INSERT INTO dim_subdivision VALUES (0, 'Unallocated', 'MIXED', FALSE, DATE '1900-01-01', NULL) "
            "ON CONFLICT (subdivision_key) DO NOTHING"
        )
    except Exception:
        connection.close()
        raise
    return connection


def replace_active_success_log(connection, source_file: str, month_key: int | None) -> None:
    """Keep one active SUCCESS audit row for a month while retaining failed attempts.

    This is called inside the same transaction as the successful load, so a failed
    reload rolls back the replacement and leaves the previous success intact.
    """
    if month_key is None:
        connection.execute(
            "DELETE FROM etl_run_log WHERE status = 'SUCCESS' AND source_file = ?",
            [source_file],
        )
    else:
        connection.execute(
            "DELETE FROM etl_run_log WHERE status = 'SUCCESS' AND (month_key = ? OR source_file = ?)",
            [month_key, source_file],
        )


def initialize_warehouse(database_path: str | Path | None = None) -> Path:
    """Initialize the idempotent warehouse schema and return its database path."""
    path = Path(database_path) if database_path is not None else DEFAULT_DATABASE
    connection = connect(path)
    connection.close()
    return path


def run() -> None:
    """Ensure the default DuckDB warehouse and schema are ready."""
    path = initialize_warehouse()
    logger.info("Warehouse: DuckDB %s ready; database is %s.", duckdb.__version__, path)
