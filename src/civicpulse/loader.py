"""Single-month and batch CSV ingestion into the PII-free DuckDB warehouse."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import logging
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Mapping, Sequence

from civicpulse import warehouse

logger = logging.getLogger(__name__)
PII_COLUMNS = {"CONSUMER_NAME", "CONTACT"}
Validator = Callable[[Mapping[str, str]], str | None]


def _timestamp(value: str | None) -> datetime | None:
    """Parse common ISO and day-first source timestamp formats without guessing."""
    if value is None or not value.strip():
        return None
    text = value.strip()
    try:
        parsed = datetime.fromisoformat(text.replace("Z", "+00:00"))
        return parsed.replace(tzinfo=None)
    except ValueError:
        pass
    for pattern in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(text, pattern)
        except ValueError:
            continue
    return None


def _normalize_header_row(raw: Mapping[str | None, str | None]) -> dict[str, str]:
    """Normalize headers, map known feeder alias, and drop PII immediately."""
    normalized = {str(key or "").strip().upper(): str(value or "") for key, value in raw.items()}
    sanitized = {key: value for key, value in normalized.items() if key not in PII_COLUMNS}
    if "FEEDER_ID" not in sanitized and "FEEDER" in sanitized:
        sanitized["FEEDER_ID"] = sanitized.pop("FEEDER")
    return sanitized


def _default_reason(row: Mapping[str, str]) -> str | None:
    """Apply deterministic built-in checks; custom Checks-role validation may follow."""
    if not row.get("DOCKET_NO", "").strip():
        return "ERR_MISSING_DOCKET_ID"
    logged = _timestamp(row.get("LOGGED_AT"))
    if logged is None:
        return "ERR_INVALID_TIMESTAMP"
    closed_text = row.get("CLOSED_AT", "").strip()
    closed = _timestamp(closed_text)
    if closed_text and closed is None:
        return "ERR_INVALID_TIMESTAMP"
    if closed is not None and closed < logged:
        return "ERR_CLOSED_BEFORE_LOGGED"
    nature = row.get("NATURE", "").strip()
    if not nature:
        return "ERR_UNKNOWN_CATEGORY"
    if "TEST" in nature.upper():
        return "EXCL_TEST_RECORD"
    if row.get("STATUS", "").strip().upper() not in {"OPEN", "CLOSED", "PENDING"}:
        return "ERR_INVALID_STATUS"
    return None


def _month_key(value: datetime | None) -> int | None:
    return value.year * 100 + value.month if value else None


def _ensure_calendar(connection, logged_at: datetime) -> int:
    calendar_date = logged_at.date()
    date_key = int(calendar_date.strftime("%Y%m%d"))
    week_ending = calendar_date + timedelta(days=(6 - calendar_date.weekday()) % 7)
    connection.execute(
        """INSERT INTO dim_calendar VALUES (?, ?, ?, ?, ?)
        ON CONFLICT (date_key) DO UPDATE SET
          full_date = excluded.full_date, year = excluded.year,
          month = excluded.month, week_ending = excluded.week_ending""",
        [date_key, calendar_date, calendar_date.year, calendar_date.month, week_ending],
    )
    return date_key


def _stable_dimension_key(kind: str, value: str) -> int:
    """Produce insertion-order-independent positive surrogate keys."""
    digest = hashlib.sha256(f"civicpulse:{kind}:{value}".encode("utf-8")).digest()
    return int.from_bytes(digest[:8], "big") & 0x7FFF_FFFF_FFFF_FFFF or 1


def _dimension_key(connection, table: str, key_column: str, name_column: str, value: str) -> int:
    found = connection.execute(f"SELECT {key_column} FROM {table} WHERE {name_column} = ?", [value]).fetchone()
    if found:
        return int(found[0])
    key = _stable_dimension_key(table, value)
    collision = connection.execute(f"SELECT {name_column} FROM {table} WHERE {key_column} = ?", [key]).fetchone()
    if collision and collision[0] != value:
        raise ValueError(f"Deterministic dimension key collision in {table}")
    if table == "dim_subdivision":
        connection.execute(
            """INSERT INTO dim_subdivision VALUES (?, ?, 'MIXED', TRUE, DATE '1900-01-01', NULL)
            ON CONFLICT (subdivision_name) DO NOTHING""", [key, value]
        )
    else:
        connection.execute(
            """INSERT INTO dim_category VALUES (?, ?, TRUE, NULL, NULL, NULL, DATE '1900-01-01', NULL)
            ON CONFLICT (nature) DO NOTHING""", [key, value]
        )
    return int(connection.execute(f"SELECT {key_column} FROM {table} WHERE {name_column} = ?", [value]).fetchone()[0])


def _insert_reject(
    connection, *, run_id: uuid.UUID, source_file: str, checksum: str, row_number: int,
    row: Mapping[str, str], reason: str, rejected_at: datetime,
) -> None:
    # `row` is already allow-listed and PII-free; never serialize the original source row.
    raw_payload = json.dumps(row, ensure_ascii=False, sort_keys=True)
    reject_id = uuid.uuid5(uuid.NAMESPACE_URL, f"{checksum}:{row_number}:{reason}")
    connection.execute(
        """INSERT INTO rejects_dockets
        (reject_id, run_id, source_file, source_row_number, file_checksum, docket_id,
         logged_at, nature, subdivision, status, mode, feeder_id, reason_code,
         reason_detail, raw_payload, rejected_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT (reject_id) DO NOTHING""",
        [reject_id, run_id, source_file, row_number, checksum,
         row.get("DOCKET_NO", "").strip() or None, _timestamp(row.get("LOGGED_AT")),
         row.get("NATURE") or None, row.get("SUBDIVISION") or None,
         row.get("STATUS") or None, row.get("MODE") or None, row.get("FEEDER_ID") or None,
         reason, reason.replace("_", " ").lower(), raw_payload, rejected_at],
    )


# Within a docket key, the greatest closure/log timestamp wins. A byte checksum
# breaks timestamp ties, making cross-file overlap independent of load order.
UPSERT_STAGE_SQL = """
INSERT INTO raw_dockets_stage VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
ON CONFLICT (docket_id) DO UPDATE SET
    logged_at = excluded.logged_at, closed_at = excluded.closed_at,
    nature = excluded.nature, subdivision = excluded.subdivision,
    status = excluded.status, mode = excluded.mode, feeder_id = excluded.feeder_id,
    cons_cat = excluded.cons_cat, month_key = excluded.month_key,
    source_file = excluded.source_file, source_row_number = excluded.source_row_number,
    file_checksum = excluded.file_checksum
WHERE COALESCE(excluded.closed_at, excluded.logged_at) >
      COALESCE(raw_dockets_stage.closed_at, raw_dockets_stage.logged_at)
   OR (COALESCE(excluded.closed_at, excluded.logged_at) =
       COALESCE(raw_dockets_stage.closed_at, raw_dockets_stage.logged_at)
       AND excluded.file_checksum > raw_dockets_stage.file_checksum)
"""

UPSERT_FACT_SQL = """
INSERT INTO fact_dockets
(docket_id, date_key, subdivision_key, category_key, feeder_id, outage_event_id,
 cons_cat, logged_at, closed_at, resolution_hours, sla_target_hours, is_sla_breach,
 is_planned_shutdown, source_file, source_row_number, file_checksum)
VALUES (?, ?, ?, ?, ?, NULL, ?, ?, ?, ?, NULL, NULL, FALSE, ?, ?, ?)
ON CONFLICT (docket_id) DO UPDATE SET
    date_key = excluded.date_key, subdivision_key = excluded.subdivision_key,
    category_key = excluded.category_key, feeder_id = excluded.feeder_id,
    cons_cat = excluded.cons_cat, logged_at = excluded.logged_at,
    closed_at = excluded.closed_at, resolution_hours = excluded.resolution_hours,
    source_file = excluded.source_file, source_row_number = excluded.source_row_number,
    file_checksum = excluded.file_checksum
WHERE COALESCE(excluded.closed_at, excluded.logged_at) >
      COALESCE(fact_dockets.closed_at, fact_dockets.logged_at)
   OR (COALESCE(excluded.closed_at, excluded.logged_at) =
       COALESCE(fact_dockets.closed_at, fact_dockets.logged_at)
       AND excluded.file_checksum > fact_dockets.file_checksum)
"""


def load_month(
    file_path: str | Path,
    database_path: str | Path | None = None,
    validator: Validator | None = None,
) -> dict[str, object]:
    """Load one CSV, quarantine every invalid row, and audit the execution."""
    path = Path(file_path)
    run_id = uuid.uuid4()
    started = datetime.now()
    started_clock = time.monotonic()
    checksum = ""
    source_file = path.name
    rows_read = rows_loaded = rows_set_aside = 0
    month_key = None
    connection = warehouse.connect(database_path)
    try:
        raw_bytes = path.read_bytes()
        checksum = hashlib.sha256(raw_bytes).hexdigest()
        text = raw_bytes.decode("utf-8-sig")
        reader = csv.DictReader(text.splitlines())
        if reader.fieldnames is None:
            raise ValueError("CSV is missing a header row")
        if len({name.strip().upper() for name in reader.fieldnames}) != len(reader.fieldnames):
            raise ValueError("CSV contains duplicate column names")
        source_rows = [_normalize_header_row(row) for row in reader]
        rows_read = len(source_rows)
        first_logged = next((_timestamp(row.get("LOGGED_AT")) for row in source_rows if _timestamp(row.get("LOGGED_AT"))), None)
        month_key = _month_key(first_logged)

        connection.execute("BEGIN TRANSACTION")
        seen_ids: set[str] = set()
        now = datetime.now()
        for row_number, row in enumerate(source_rows, start=1):
            reason = _default_reason(row)
            if reason is None and validator is not None:
                reason = validator(row)
            docket_id = row.get("DOCKET_NO", "").strip()
            if reason is None and docket_id in seen_ids:
                reason = "EXCL_DUPLICATE_CHANNEL"
            if reason is not None:
                _insert_reject(connection, run_id=run_id, source_file=source_file,
                               checksum=checksum, row_number=row_number, row=row,
                               reason=reason, rejected_at=now)
                rows_set_aside += 1
                continue

            seen_ids.add(docket_id)
            logged_at = _timestamp(row.get("LOGGED_AT"))
            assert logged_at is not None
            closed_at = _timestamp(row.get("CLOSED_AT"))
            nature = row.get("NATURE", "").strip().upper()
            subdivision = row.get("SUBDIVISION", "").strip() or "Unallocated"
            status = row.get("STATUS", "").strip().upper()
            mode = row.get("MODE", "").strip() or None
            feeder = row.get("FEEDER_ID", "").strip() or None
            cons_cat = row.get("CONS_CAT", "").strip().upper() or None
            month = _month_key(logged_at)
            assert month is not None
            subdivision_key = _dimension_key(connection, "dim_subdivision", "subdivision_key", "subdivision_name", subdivision)
            category_key = _dimension_key(connection, "dim_category", "category_key", "nature", nature)
            date_key = _ensure_calendar(connection, logged_at)
            connection.execute(UPSERT_STAGE_SQL, [
                docket_id, logged_at, closed_at, nature, subdivision, status, mode,
                feeder, cons_cat, month, source_file, row_number, checksum,
            ])
            resolution = (closed_at - logged_at).total_seconds() / 3600 if closed_at else None
            connection.execute(UPSERT_FACT_SQL, [
                docket_id, date_key, subdivision_key, category_key, feeder, cons_cat,
                logged_at, closed_at, resolution, source_file, row_number, checksum,
            ])
            rows_loaded += 1

        if rows_read != rows_loaded + rows_set_aside:
            raise AssertionError("row accounting invariant failed")
        finished = datetime.now()
        # Replace only the previous active success for this month; failed attempts
        # remain in the audit history. Both operations commit atomically.
        warehouse.replace_active_success_log(connection, source_file, month_key)
        connection.execute(
            """INSERT INTO etl_run_log
            (run_id, source_file, month_key, file_checksum, started_at, finished_at,
             status, rows_read, rows_loaded, rows_set_aside, error_message,
             duration_seconds, loaded_at, error_summary)
            VALUES (?, ?, ?, ?, ?, ?, 'SUCCESS', ?, ?, ?, NULL, ?, ?, NULL)""",
            [run_id, source_file, month_key, checksum, started, finished,
             rows_read, rows_loaded, rows_set_aside,
             max(0.0, time.monotonic() - started_clock), finished],
        )
        connection.execute("COMMIT")
        return {"run_id": str(run_id), "source_file": source_file, "status": "SUCCESS",
                "rows_read": rows_read, "rows_loaded": rows_loaded, "rows_set_aside": rows_set_aside}
    except Exception as exc:
        try:
            connection.execute("ROLLBACK")
        except Exception:
            pass
        finished = datetime.now()
        try:
            connection.execute(
                """INSERT INTO etl_run_log
                (run_id, source_file, month_key, file_checksum, started_at, finished_at,
                 status, rows_read, rows_loaded, rows_set_aside, error_message,
                 duration_seconds, loaded_at, error_summary)
                VALUES (?, ?, ?, ?, ?, ?, 'FAILED', ?, ?, ?, ?, ?, ?, ?)""",
                [run_id, source_file, month_key, checksum, started, finished,
                 rows_read, rows_loaded, rows_set_aside, type(exc).__name__,
                 max(0.0, time.monotonic() - started_clock), finished, type(exc).__name__],
            )
            connection.execute("COMMIT")
        except Exception:
            logger.exception("Unable to record failed ETL run %s", run_id)
        raise
    finally:
        connection.close()


def load_batch(
    files: Sequence[str | Path], database_path: str | Path | None = None,
    validator: Validator | None = None,
) -> list[dict[str, object]]:
    """Process each file independently; a failure is audited and does not stop later files."""
    results = []
    for path in files:
        try:
            results.append(load_month(path, database_path, validator))
        except Exception as exc:
            results.append({"source_file": Path(path).name, "status": "FAILED",
                            "error": type(exc).__name__})
    return results


def run() -> None:
    """Keep compatibility with the foundation readiness pipeline."""
    logger.info("Loader: single-month and batch CSV ingestion available via python -m civicpulse.loader.")


def _ordered_files(input_dir: Path, order: str, custom_order: Sequence[str] | None) -> list[Path]:
    files = sorted(input_dir.glob("*.csv"), key=lambda item: item.name)
    if order == "reverse":
        files.reverse()
    elif order == "custom":
        if not custom_order:
            raise ValueError("--order custom requires --custom-order with CSV names in load order")
        by_name = {path.name: path for path in files}
        requested = [Path(value).name for value in custom_order]
        if len(set(requested)) != len(requested) or set(requested) != set(by_name):
            raise ValueError("--custom-order must list every CSV basename exactly once")
        files = [by_name[name] for name in requested]
    return files


def main(argv: list[str] | None = None) -> int:
    """CLI supporting one file or ordered monthly batches."""
    parser = argparse.ArgumentParser(description="Load CivicPulse monthly docket CSV files")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--file", help="load one monthly CSV")
    selection.add_argument("--input-dir", help="load monthly CSVs from this directory")
    selection.add_argument("--all-months", action="store_true", help="load all CSV files from data/raw")
    parser.add_argument("--database", help="DuckDB path (defaults to data/warehouse/civicpulse.duckdb)")
    parser.add_argument("--order", choices=("forward", "reverse", "custom"), default="forward")
    parser.add_argument("--custom-order", nargs="+", help="CSV basenames, in desired order, for --order custom")
    parser.add_argument("--limit", type=int, help="load at most the first N files after ordering")
    args = parser.parse_args(argv)
    if args.limit is not None and args.limit < 1:
        parser.error("--limit must be a positive integer")
    if args.file:
        if args.limit is not None or args.order != "forward" or args.custom_order:
            parser.error("--limit/--order options apply only to batch loads")
        files = [Path(args.file)]
    else:
        input_dir = Path(args.input_dir) if args.input_dir else Path(__file__).resolve().parents[2] / "data" / "raw"
        try:
            files = _ordered_files(input_dir, args.order, args.custom_order)
        except ValueError as exc:
            parser.error(str(exc))
        if not files:
            parser.error(f"no monthly CSV files found in {input_dir}")
        if args.limit is not None:
            files = files[:args.limit]
    results = load_batch(files, args.database)
    print(json.dumps(results, sort_keys=True))
    return 1 if any(result["status"] == "FAILED" for result in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
