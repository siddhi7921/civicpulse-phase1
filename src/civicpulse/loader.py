"""Single-month CSV ingestion with PII-safe Parquet staging and audit logging."""

from __future__ import annotations

import hashlib
import logging
import time
import uuid
from pathlib import Path
from typing import Any

import pandas as pd

from civicpulse import checks, warehouse

logger = logging.getLogger(__name__)
PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"
STAGING_DIR = PROJECT_ROOT / "data" / "staging"

PII_COLUMNS = {"CONSUMER_NAME", "CONTACT"}
REQUIRED_COLUMNS = {"DOCKET_NO", "LOGGED_AT", "CLOSED_AT", "NATURE", "SUBDIVISION", "STATUS"}


def _read_pii_free(path: Path) -> pd.DataFrame:
    """Read CSV as strings and immediately remove source PII before any processing."""
    frame = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)
    frame.drop(columns=[column for column in PII_COLUMNS if column in frame.columns], inplace=True)
    return frame


def load_month(path: str | Path, *, database_path: str | Path | None = None,
               staging_dir: str | Path | None = None) -> dict[str, Any]:
    """Load exactly one monthly CSV; reruns of identical bytes are no-ops."""
    source = Path(path).expanduser().resolve()
    if not source.is_file() or source.suffix.lower() != ".csv":
        raise FileNotFoundError(f"Monthly CSV not found: {source.name}")
    started = time.monotonic()
    data = source.read_bytes()
    checksum = hashlib.sha256(data).hexdigest()
    file_name = source.name
    run_id = str(uuid.uuid4())
    month_guess = _month_from_name(source.stem)
    db_path = Path(database_path) if database_path else warehouse.DEFAULT_DB_PATH
    stage_dir = Path(staging_dir) if staging_dir else STAGING_DIR
    stage_dir.mkdir(parents=True, exist_ok=True)
    warehouse.initialize(db_path)

    # This lookup occurs before parsing, so identical bytes never duplicate rows.
    if month_guess and warehouse.has_input(db_path, month_guess, checksum):
        result = {"run_id": run_id, "source_file": file_name, "month_key": month_guess,
                  "file_checksum": checksum, "rows_read": 0, "rows_loaded": 0,
                  "rows_set_aside": 0, "status": "NO_OP"}
        warehouse.record_run(db_path, result, time.monotonic() - started)
        logger.info("Skipped previously loaded monthly input %s.", file_name)
        return result

    rows_read = 0
    try:
        frame = _read_pii_free(source)
        rows_read = len(frame)
        missing = REQUIRED_COLUMNS - set(frame.columns)
        if missing:
            raise ValueError("CSV is missing required columns")
        stage, rejects = checks.classify_rows(frame, source_file=file_name, checksum=checksum)
        if len(stage) + len(rejects) != rows_read:
            raise AssertionError("Monthly row accounting invariant failed")
        month_key = int(stage["month_key"].iloc[0]) if not stage.empty else month_guess
        if month_key is None:
            raise ValueError("Cannot infer reporting month from file name or valid docket timestamps")
        if month_guess is not None and any(int(value) != month_guess for value in stage["month_key"].unique()):
            raise ValueError("Input contains docket timestamps outside its named reporting month")

        # Replace the month's previous load atomically within DuckDB. Stage output
        # is written only after validation and warehouse transaction succeeds.
        warehouse.replace_month(db_path, month_key, file_name, stage, rejects)
        parquet_path = stage_dir / f"{month_key}_{checksum[:12]}.parquet"
        stage.to_parquet(parquet_path, index=False)
        result = {"run_id": run_id, "source_file": file_name, "month_key": month_key,
                  "file_checksum": checksum, "rows_read": rows_read,
                  "rows_loaded": len(stage), "rows_set_aside": len(rejects), "status": "SUCCESS"}
        if result["rows_read"] != result["rows_loaded"] + result["rows_set_aside"]:
            raise AssertionError("Monthly row accounting invariant failed")
        warehouse.record_run(db_path, result, time.monotonic() - started)
        return result
    except Exception as exc:
        failure = {"run_id": run_id, "source_file": file_name, "month_key": month_guess,
                   "file_checksum": checksum, "rows_read": rows_read, "rows_loaded": 0,
                   "rows_set_aside": 0, "status": "FAILED",
                   "error_summary": f"{type(exc).__name__}: monthly input was not loaded"}
        warehouse.record_run(db_path, failure, time.monotonic() - started)
        raise


def _month_from_name(stem: str) -> int | None:
    import re
    match = re.search(r"(?<!\d)(20\d{2})[_-]?(0[1-9]|1[0-2])(?!\d)", stem)
    return int(match.group(1) + match.group(2)) if match else None


def run(month: str | None = None) -> list[dict[str, Any]]:
    """Load one requested YYYY_MM file or all monthly CSVs in data/raw."""
    if month:
        if not __import__("re").fullmatch(r"20\d{2}_(0[1-9]|1[0-2])", month):
            raise ValueError("--month must use YYYY_MM format")
        matches = sorted(RAW_DIR.glob(f"*{month}*.csv"))
        if len(matches) != 1:
            raise FileNotFoundError(f"Expected exactly one raw CSV for {month}; found {len(matches)}")
        return [load_month(matches[0])]
    files = sorted(RAW_DIR.glob("*.csv"))
    if not files:
        logger.info("No monthly CSVs found in %s; initialized the warehouse only.", RAW_DIR)
        warehouse.initialize()
        return []
    return [load_month(path) for path in files]
