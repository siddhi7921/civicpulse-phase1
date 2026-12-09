"""DuckDB warehouse schema and SQL-file-driven build helpers."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import duckdb

logger = logging.getLogger(__name__)
DEFAULT_DATABASE = Path(__file__).resolve().parents[2] / "data" / "warehouse" / "civicpulse.duckdb"
SQL_DIRECTORY = Path(__file__).resolve().parents[2] / "sql"

# Raw staging, rejects, and run audit remain loader-owned operational tables.
SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS raw_dockets_stage (
    docket_id VARCHAR PRIMARY KEY, logged_at TIMESTAMP NOT NULL, closed_at TIMESTAMP,
    nature VARCHAR NOT NULL, subdivision VARCHAR NOT NULL, status VARCHAR NOT NULL,
    mode VARCHAR, feeder_id VARCHAR, cons_cat VARCHAR, month_key INTEGER NOT NULL,
    source_file VARCHAR NOT NULL, source_row_number BIGINT NOT NULL, file_checksum VARCHAR NOT NULL
);
CREATE TABLE IF NOT EXISTS rejects_dockets (
    reject_id UUID PRIMARY KEY, run_id UUID NOT NULL, source_file VARCHAR NOT NULL,
    source_row_number BIGINT NOT NULL, file_checksum VARCHAR NOT NULL, docket_id VARCHAR,
    logged_at TIMESTAMP, nature VARCHAR, subdivision VARCHAR, status VARCHAR, mode VARCHAR,
    feeder_id VARCHAR, reason_code VARCHAR NOT NULL, reason_detail VARCHAR,
    raw_payload VARCHAR NOT NULL, rejected_at TIMESTAMP NOT NULL
);
CREATE TABLE IF NOT EXISTS etl_run_log (
    run_id UUID PRIMARY KEY, source_file VARCHAR NOT NULL, month_key INTEGER,
    file_checksum VARCHAR NOT NULL, started_at TIMESTAMP NOT NULL, finished_at TIMESTAMP NOT NULL,
    status VARCHAR NOT NULL, rows_read BIGINT NOT NULL, rows_loaded BIGINT NOT NULL,
    rows_set_aside BIGINT NOT NULL, error_message VARCHAR, duration_seconds DOUBLE NOT NULL,
    loaded_at TIMESTAMP NOT NULL, error_summary VARCHAR
);
"""

# Explicit dependency order; never use filesystem alphabetical order for SQL builds.
BUILD_SQL_FILES = (
    "dim_subdivision.sql",
    "dim_category.sql",
    "dim_calendar.sql",
    "fact_dockets.sql",
    "fact_feeder_events.sql",
    "agg_daily_service_metrics.sql",
)


def connect(database_path: str | Path | None = None) -> duckdb.DuckDBPyConnection:
    """Open a DuckDB database and ensure the loader-owned operational schema exists."""
    path = Path(database_path) if database_path is not None else DEFAULT_DATABASE
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = duckdb.connect(str(path))
    try:
        connection.execute(SCHEMA_DDL)
    except Exception:
        connection.close()
        raise
    return connection


def build_warehouse(connection: duckdb.DuckDBPyConnection) -> None:
    """Execute documented table DDL/refresh SQL files from disk in dependency order."""
    for filename in BUILD_SQL_FILES:
        sql_path = SQL_DIRECTORY / filename
        if not sql_path.is_file():
            raise FileNotFoundError(f"Required warehouse SQL file is missing: {sql_path}")
        connection.execute(sql_path.read_text(encoding="utf-8"))


def initialize_warehouse(database_path: str | Path | None = None) -> Path:
    """Initialize schema and build warehouse tables from existing staging rows."""
    path = Path(database_path) if database_path is not None else DEFAULT_DATABASE
    connection = connect(path)
    try:
        build_warehouse(connection)
    finally:
        connection.close()
    return path


def replace_active_success_log(connection, source_file: str, month_key: int | None) -> None:
    """Keep one active SUCCESS audit row for a month while retaining failed attempts."""
    if month_key is None:
        connection.execute("DELETE FROM etl_run_log WHERE status = 'SUCCESS' AND source_file = ?", [source_file])
    else:
        connection.execute(
            "DELETE FROM etl_run_log WHERE status = 'SUCCESS' AND (month_key = ? OR source_file = ?)",
            [month_key, source_file],
        )


def run() -> None:
    """Build the default DuckDB warehouse from its current PII-free staging table."""
    path = initialize_warehouse()
    logger.info("DuckDB warehouse SQL build complete: %s", path)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build CivicPulse DuckDB tables from documented SQL files")
    parser.add_argument("--build", action="store_true", help="execute dimensions, facts, and daily summary SQL")
    parser.add_argument("--database", help="DuckDB path (defaults to data/warehouse/civicpulse.duckdb)")
    args = parser.parse_args(argv)
    if not args.build:
        parser.error("specify --build to run the warehouse SQL build")
    initialize_warehouse(args.database)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
