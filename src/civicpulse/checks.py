"""Pandera schemas and deterministic row-level docket validation."""

from __future__ import annotations

import os
import re
from datetime import datetime
from typing import Any

import pandas as pd
import pandera.pandas as pa

# Canonical vocabularies explicitly called out by the project brief. Deployments
# can extend these via comma-separated environment variables rather than silently
# treating arbitrary source values as valid.
NATURE_ALIASES = {
    "NO SUPPLY": "NO SUPPLY", "NO SUPPLY AREA": "NO SUPPLY",
    "POWER FAILURE": "NO SUPPLY", "VOLTAGE": "VOLTAGE",
    "LOW VOLTAGE": "VOLTAGE", "HIGH VOLTAGE": "VOLTAGE",
    "BILLING": "BILLING", "BILLING COMPLAINT": "BILLING",
    "NEW CONNECTION": "NEW CONNECTION", "NEW CONNECTIONS": "NEW CONNECTION",
    "TEST": "TEST", "TEST RECORD": "TEST",
}
VALID_NATURES = set(NATURE_ALIASES.values()) | {
    item.strip().upper() for item in os.getenv("CIVICPULSE_CATEGORIES", "").split(",") if item.strip()
}
VALID_STATUSES = {"OPEN", "CLOSED", "PENDING"}

# Pandera schemas document and enforce the PII-free persisted contracts.
STAGE_SCHEMA = pa.DataFrameSchema(
    {
        "docket_id": pa.Column(str, nullable=False),
        "logged_at": pa.Column(pa.DateTime, nullable=False),
        "closed_at": pa.Column(pa.DateTime, nullable=True),
        "nature": pa.Column(str, nullable=False),
        "subdivision": pa.Column(str, nullable=False),
        "status": pa.Column(str, nullable=False),
        "mode": pa.Column(str, nullable=True),
        "feeder_id": pa.Column(str, nullable=True),
        "cons_cat": pa.Column(str, nullable=True),
        "month_key": pa.Column(int, nullable=False),
        "source_file": pa.Column(str, nullable=False),
        "source_row_number": pa.Column(int, nullable=False),
        "file_checksum": pa.Column(str, nullable=False),
    }, strict=True, coerce=True,
)

REJECT_SCHEMA = pa.DataFrameSchema(
    {
        "reject_id": pa.Column(str, nullable=False, unique=True),
        "source_file": pa.Column(str, nullable=False),
        "source_row_number": pa.Column(int, nullable=False),
        "file_checksum": pa.Column(str, nullable=False),
        "docket_id": pa.Column(str, nullable=True),
        "logged_at": pa.Column(pa.DateTime, nullable=True),
        "nature": pa.Column(str, nullable=True),
        "subdivision": pa.Column(str, nullable=True),
        "status": pa.Column(str, nullable=True),
        "mode": pa.Column(str, nullable=True),
        "feeder_id": pa.Column(str, nullable=True),
        "reason_code": pa.Column(str, nullable=False),
        "reason_detail": pa.Column(str, nullable=True),
        "set_aside_at": pa.Column(pa.DateTime, nullable=False),
    }, strict=True, coerce=True,
)


def _text(value: Any) -> str:
    if value is None or pd.isna(value):
        return ""
    return str(value).strip()


def parse_timestamp(value: Any) -> datetime | None:
    """Parse accepted timestamp forms without guessing invalid values."""
    text = _text(value)
    if not text:
        return None
    try:
        parsed = pd.to_datetime(text, errors="coerce", dayfirst=True, format="mixed")
        if pd.isna(parsed):
            return None
        # Warehouse contract uses timezone-naive local timestamps; source timezone
        # is a client clarification and must not be inferred here.
        if getattr(parsed, "tzinfo", None) is not None:
            parsed = parsed.tz_localize(None)
        return parsed.to_pydatetime()
    except (TypeError, ValueError, OverflowError):
        return None


def normalize_nature(value: Any) -> str:
    text = re.sub(r"\s+", " ", _text(value)).upper()
    return NATURE_ALIASES.get(text, text)


def _normalize_subdivision(value: Any) -> str:
    text = re.sub(r"\s+", " ", _text(value))
    return text if text else "Unallocated"


def _configured_subdivisions() -> set[str]:
    return {re.sub(r"\s+", " ", name.strip()).casefold()
            for name in os.getenv("CIVICPULSE_SUBDIVISIONS", "").split(",") if name.strip()}


def classify_rows(frame: pd.DataFrame, *, source_file: str, checksum: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return canonical staged rows and PII-free rejects, one disposition per input row."""
    now = datetime.now()
    records: list[dict[str, Any]] = []
    for index, row in frame.iterrows():
        # Read only the allow-listed columns; never copy or serialize the source row.
        docket = _text(row.get("DOCKET_NO")) or None
        logged = parse_timestamp(row.get("LOGGED_AT"))
        closed = parse_timestamp(row.get("CLOSED_AT"))
        nature = normalize_nature(row.get("NATURE")) or None
        raw_subdivision = _text(row.get("SUBDIVISION"))
        subdivision = _normalize_subdivision(raw_subdivision)
        status = _text(row.get("STATUS")).upper() or None
        mode = _text(row.get("MODE")) or None
        feeder = _text(row.get("FEEDER", row.get("FEEDER_ID"))).upper() or None
        cons_cat = _text(row.get("CONS_CAT")).upper() or None
        row_number = int(index) + 1

        reason = None
        if not docket:
            reason = "ERR_MISSING_DOCKET_ID"
        elif logged is None:
            reason = "ERR_INVALID_TIMESTAMP"
        elif closed is not None and closed < logged:
            reason = "ERR_CLOSED_BEFORE_LOGGED"
        elif nature == "TEST" or (nature and "TEST" in nature):
            reason = "EXCL_TEST_RECORD"
        elif nature not in VALID_NATURES:
            reason = "ERR_UNKNOWN_CATEGORY"
        elif nature in {"BILLING", "NEW CONNECTION"}:
            reason = "EXCL_NON_SCOPE_CATEGORY"
        elif raw_subdivision and _configured_subdivisions() and raw_subdivision.casefold() not in _configured_subdivisions():
            reason = "ERR_UNKNOWN_SUBDIVISION"
        elif status not in VALID_STATUSES:
            reason = "ERR_INVALID_STATUS"

        clean = {
            "docket_id": docket, "logged_at": logged, "closed_at": closed,
            "nature": nature, "subdivision": subdivision, "status": status,
            "mode": mode, "feeder_id": feeder, "cons_cat": cons_cat,
            "month_key": logged.year * 100 + logged.month if logged else None,
            "source_file": source_file, "source_row_number": row_number,
            "file_checksum": checksum,
        }
        if reason:
            # Keep diagnostics generic: source values may contain user-provided data.
            records.append({"kind": "reject", "clean": clean, "reason": reason})
        else:
            records.append({"kind": "valid", "clean": clean})

    valid = [item["clean"] for item in records if item["kind"] == "valid"]
    rejects = [_reject(item["clean"], item["reason"], checksum, source_file, now)
               for item in records if item["kind"] == "reject"]

    # Deterministic canonicalization: earliest log wins; latest closure is retained.
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in valid:
        grouped.setdefault(item["docket_id"], []).append(item)
    canonical: list[dict[str, Any]] = []
    for docket_id, group in grouped.items():
        group.sort(key=lambda item: (item["logged_at"], item["source_row_number"]))
        winner = group[0].copy()
        closes = [item["closed_at"] for item in group if item["closed_at"] is not None]
        if closes:
            winner["closed_at"] = max(closes)
            if winner["status"] in {"OPEN", "PENDING"}:
                winner["status"] = "CLOSED"
        canonical.append(winner)
        for duplicate in group[1:]:
            rejects.append(_reject(duplicate, "EXCL_DUPLICATE_CHANNEL", checksum, source_file, now))

    # A row which is a valid secondary duplicate accounts as a reject. The winner
    # retains the provenance of the earliest channel row.
    stage_frame = pd.DataFrame(canonical, columns=list(STAGE_SCHEMA.columns))
    reject_frame = pd.DataFrame(rejects, columns=list(REJECT_SCHEMA.columns))
    if not stage_frame.empty:
        stage_frame = STAGE_SCHEMA.validate(stage_frame)
    if not reject_frame.empty:
        reject_frame = REJECT_SCHEMA.validate(reject_frame)
    return stage_frame, reject_frame


def _reject(clean: dict[str, Any], reason: str, checksum: str, source_file: str, now: datetime) -> dict[str, Any]:
    import uuid
    identity = f"{checksum}:{clean['source_row_number']}:{reason}"
    return {
        "reject_id": str(uuid.uuid5(uuid.NAMESPACE_URL, identity)),
        "source_file": source_file,
        "source_row_number": clean["source_row_number"],
        "file_checksum": checksum,
        "docket_id": clean["docket_id"], "logged_at": clean["logged_at"],
        "nature": clean["nature"], "subdivision": clean["subdivision"],
        "status": clean["status"], "mode": clean["mode"],
        "feeder_id": clean["feeder_id"], "reason_code": reason,
        "reason_detail": None, "set_aside_at": now,
    }


def quality_note(rejects: pd.DataFrame) -> dict[str, int]:
    """Summarize monthly rejected/excluded row counts by reason code."""
    if rejects.empty:
        return {}
    return {str(reason): int(count) for reason, count in rejects["reason_code"].value_counts().items()}


def run() -> None:
    """Compatibility hook for the pipeline's checks step."""
    return None
