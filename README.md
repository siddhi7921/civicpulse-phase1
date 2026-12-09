# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. This repository establishes a Python pipeline skeleton, data directory layout, readiness checks for the planned analytics workflow, and a DuckDB warehouse for monthly docket data.

## Repository structure

```text
.
├── data/
│   ├── raw/          # Source dockets; data files are ignored, .gitkeep is tracked
│   ├── staging/      # Intermediate Parquet data
│   └── warehouse/    # DuckDB warehouse artifacts
├── src/civicpulse/
│   ├── checks.py     # Pandera schema and row-check readiness
│   ├── dashboard.py  # Streamlit SLA analytics placeholder
│   ├── loader.py     # Single-month and batch CSV ingestion
│   ├── measures.py   # Feeder events and restoration SLA readiness
│   └── warehouse.py # DuckDB warehouse schema and helpers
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
pytest
```

## Loading docket data

Run commands from the repository root. The input monthly CSVs should be in `data/raw/`; source PII columns (`CONSUMER_NAME` and `CONTACT`) are removed before records reach the warehouse or quarantine tables.

Load one month (Task 1):

```bash
python -m civicpulse.loader --file data/raw/2025-01.csv
```

Load every `*.csv` monthly export from `data/raw/` (Task 4):

```bash
python -m civicpulse.loader --all-months
```

Or select another input directory and warehouse database:

```bash
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb
```

Each file gets an independent transaction and `etl_run_log` record. A failed file is logged and does not roll back successful files; batch mode continues processing remaining files and returns a non-zero exit code if any file failed. Docket and dimension keys are upserted, and overlapping docket records resolve to the latest closure/log event timestamp.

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
