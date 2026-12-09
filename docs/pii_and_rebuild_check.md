# PII Boundary and One-Command Rebuild Verification

## BRD personal data fields checked

The BRD-derived `docs/project_spec.md` explicitly lists `CONSUMER_NAME` and `CONTACT` as PII. It defines `DOCKET_NO` as the complaint reference/key, not as consumer identity. The loader additionally strips common personal-data aliases: `ADDRESS`, `CONSUMER_ADDRESS`, `PHONE`, `PHONE_NUMBER`, `MOBILE`, `MOBILE_NUMBER`, `EMAIL`, `EMAIL_ADDRESS`, `CUSTOMER_NAME`, `CUSTOMER_ADDRESS`, `CUSTOMER_ID`, and `CONSUMER_ID`.

## Repository, DuckDB, and dashboard search results

Source inspection found intentional field-name references in the BRD/design documentation, the loader exclusion list, and test fixtures used to exercise the PII boundary. These are policy/exclusion references and synthetic test inputs, not production consumer records. The test fixture writes its synthetic values only into temporary raw CSVs during test execution.

The loader normalizes CSV header names and removes denied personal-data columns before row validation, staging, reject serialization, or warehouse writes. Its reject payload uses only the sanitized row mapping. The inspected SQL schemas and dashboard code do not select or persist consumer names, contacts, addresses, phone numbers, or email addresses. Runtime table/view column and value checks are implemented in `tests/test_pii_and_one_command_rebuild.py`; they cover staging, rejects, audit, dimensions, facts, daily summary, and geography/category views.

## One-command clean rebuild check

The repository command is:

```bash
python pipeline.py
```

It discovers CSVs under `data/raw/`, uses the loader to sanitize and load them, and refreshes the documented SQL warehouse tables. When `data/raw/` is empty it builds the empty warehouse schema rather than synthesizing sample consumer data. The integration test exercises the same pipeline entry point with a temporary raw CSV and a new temporary DuckDB file, then checks expected tables, successful row accounting, and absence of PII columns and synthetic PII values in persisted tables/views.

**Execution status:** This note records the repository implementation and automated verification coverage. A fresh terminal run deleting `data/warehouse/*.duckdb*`, then running `python pipeline.py` and `pytest -v`, was not performed as part of this source inspection; do not treat a live clean-database run as confirmed until those commands complete successfully.
