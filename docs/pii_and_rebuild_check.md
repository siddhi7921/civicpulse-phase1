# PII Boundary and One-Command Rebuild Verification

## BRD personal data fields checked

The repository's BRD-derived `docs/project_spec.md` explicitly identifies `CONSUMER_NAME` and `CONTACT` as personal data that must be dropped immediately during ingestion. It lists `DOCKET_NO` as the non-PII complaint reference/key, not as consumer identity. The loader also strips common personal-field aliases not enumerated in that BRD: `ADDRESS`, `CONSUMER_ADDRESS`, `PHONE`, `PHONE_NUMBER`, `MOBILE`, `MOBILE_NUMBER`, `EMAIL`, `EMAIL_ADDRESS`, `CUSTOMER_NAME`, `CUSTOMER_ADDRESS`, `CUSTOMER_ID`, and `CONSUMER_ID`.

## Repository, DuckDB, and dashboard search results

Searches cover `docs/`, `src/`, `sql/`, `scripts/`, `tests/`, README, dashboard source, and runtime DuckDB schemas/values. Field-name hits in source are intentional: the BRD documents the exclusions, and `src/civicpulse/loader.py` holds the deny-list and removes those fields while normalizing each CSV header, before validation, staging, reject payload serialization, or warehouse writes. Source fixtures in tests use generated fake PII exclusively in temporary raw CSVs to test this boundary.

The persistent DuckDB schema consists of `raw_dockets_stage`, `rejects_dockets`, `etl_run_log`, dimensions (`dim_subdivision`, `dim_category`, `dim_calendar`), facts (`fact_dockets`, `fact_feeder_events`), `daily_service_summary`, and the two dimension views (`dim_geography`, `dim_fault_category`). The automated integration test checks every table/view column via `PRAGMA table_info`, scans textual values in every table/view for fixture name, phone, and address values, and checks dashboard/SQL source for PII fields and values. The dashboard imports canonical KPI functions and does not select source personal fields. The only test fixture location containing fake personal values at runtime is the temporary `data/raw`-style test input; output tables and dashboard/SQL files contain none.

## One-command clean rebuild check

The exact clean-rebuild command exercised by `tests/test_pii_and_one_command_rebuild.py` is:

```bash
python pipeline.py --raw-dir <temporary-raw-dir> --database <temporary-warehouse>/civicpulse.duckdb
```

The test deletes the target database before invoking the command. It asserts a successful exit, successful ETL accounting, populated staging/reject/audit and all dimension, fact, and daily tables, zero personal columns/fixture values in persisted tables and views, and no PII in dashboard or SQL source. In normal use, the same end-to-end rebuild is `python pipeline.py` from repository root, using `data/raw/` and `data/warehouse/civicpulse.duckdb`. An empty raw directory builds an empty schema cleanly, with no sample-data fallback.
