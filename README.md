# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. This repository establishes a Python pipeline skeleton, data directory layout, readiness checks for the planned analytics workflow, and a local DuckDB warehouse.

## Repository structure

```text
.
├── data/
│   ├── raw/          # Source dockets; data files are ignored, .gitkeep is tracked
│   ├── staging/      # Intermediate Parquet data
│   └── warehouse/    # DuckDB warehouse artifacts
├── scripts/
│   └── list_monthly_files.py
├── src/civicpulse/
│   ├── checks.py     # Pandera schema and row-check readiness
│   ├── dashboard.py  # Streamlit SLA analytics placeholder
│   ├── loader.py     # Single-month and ordered batch CSV ingestion
│   ├── measures.py   # Feeder events and restoration SLA readiness
│   └── warehouse.py  # DuckDB warehouse schema and helpers
├── tests/
├── pipeline.py
├── requirements.txt
└── Dockerfile
```

## Local setup (Python 3.11+)

From the repository root:

```bash
python -m pip install -r requirements.txt
python pipeline.py
pytest -v
```

## Loading docket data

Run commands from the repository root. Monthly CSVs should be in `data/raw/`. Source PII columns (`CONSUMER_NAME` and `CONTACT`) are dropped immediately after reading and before staging or the PII-free `rejects_dockets` payload.

### Task 1: Load one month

```bash
python -m civicpulse.loader --file data/raw/2025-01.csv
```

### Task 4: Out-of-order 12-month idempotent batch

Start by listing the monthly files in chronological order. The script prints the count and exits with an error if fewer than 12 matching files are present:

```bash
python scripts/list_monthly_files.py --input-dir data/raw
```

Run the first two monthly files to verify their successful `etl_run_log` entries before the full batch:

```bash
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward --limit 2
```

Load all monthly exports in chronological (forward) order:

```bash
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward
```

Load all exports in reverse chronological order into a fresh database to verify order equivalence:

```bash
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse-reverse.duckdb --order reverse
```

For an explicitly specified shuffle, use `--order custom` followed by all CSV basenames in the desired order:

```bash
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse-shuffled.duckdb --order custom --custom-order 2025-06.csv 2025-01.csv 2025-12.csv 2025-03.csv 2025-10.csv 2025-02.csv 2025-08.csv 2025-04.csv 2025-11.csv 2025-05.csv 2025-09.csv 2025-07.csv
```

Check for duplicate fact keys with this SQL:

```sql
SELECT docket_id, COUNT(*)
FROM fact_dockets
GROUP BY docket_id
HAVING COUNT(*) > 1;
```

Each file is processed in an independent transaction. Successful reloads replace the prior active `SUCCESS` run-log row for that month (failed attempts remain auditable); `rows_read = rows_loaded + rows_set_aside` is enforced before a run is marked successful. Docket upserts choose the row with the greatest closure/log timestamp, breaking timestamp ties by file checksum. Dimension surrogate keys are stable across load order.

## Docker

```bash
docker build -t civicpulse-phase1 .
docker run --rm civicpulse-phase1
```

## Git branching and pull request workflow

1. Start from the up-to-date `main` branch: `git switch main` and `git pull origin main`.
2. Create a focused feature branch, for example: `git switch -c feat/your-change`.
3. Make and test the work with `python pipeline.py` and `pytest`.
4. Commit and push, then open a pull request against `main`.

## Team Role Allocation

| Role | Responsibilities | Assigned Member |
|---|---|---|
| Loader | Raw monthly ingestion, PII stripping, Parquet staging | Siddhinath |
| Checks | Pandera schema validation, row-check reason codes | Manali |
| Warehouse | DuckDB fact, dimension, daily tables, idempotency | Siddhinath |
| Measures | Feeder-fault grouping, urban vs. rural SLA, median/p90, backlog metrics | Harshini |
| Dashboard & Report | Live Streamlit app, management findings report | Piyush |
