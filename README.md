# CivicPulse Phase 1: Data Foundation and Service Analytics

## Day 9 monthly ETL

Install dependencies with `pip install -r requirements.txt`. Put source monthly CSVs in the ignored `data/raw/` directory, then run either:

```bash
python pipeline.py --month 2025_11
python pipeline.py
pytest
```

The loader hashes exact source bytes, immediately drops `CONSUMER_NAME` and `CONTACT`, normalizes and validates rows, applies deterministic duplicate resolution, writes sanitized Parquet to `data/staging/`, and persists the staging, rejects, and run audit tables in `data/warehouse/civicpulse.duckdb`. Byte-identical `(month_key, checksum)` reruns are logged as `NO_OP`. Every successful run enforces `rows_read = rows_loaded + rows_set_aside`.

The recognized subdivisions and any additional category vocabularies are not enumerated in the supplied specification. To enable strict subdivision validation, provide the confirmed names as `CIVICPULSE_SUBDIVISIONS` (comma-separated); add approved nature names with `CIVICPULSE_CATEGORIES`. No unconfirmed subdivision or category mapping is assumed. The Day 9 loader initializes the documented warehouse schema; downstream fact/dimension population is outside this single-month loader scope.

Raw source CSVs and generated Parquet/database files must remain local and are gitignored.
