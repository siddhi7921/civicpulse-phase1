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
├── sql/              # Documented, idempotent DuckDB table builds
├── src/civicpulse/
│   ├── checks.py
│   ├── dashboard.py
│   ├── loader.py
│   ├── measures.py
│   └── warehouse.py
├── tests/
├── pipeline.py
├── requirements.txt
└── Dockerfile
```

## Local setup (Python 3.11+)

Run from the repository root:

```bash
python -m pip install -r requirements.txt
python pipeline.py
pytest -v
```

## Documented SQL warehouse tables

Each SQL file begins with a comment documenting its table, source, and row grain. Run order is dimensions, facts, then daily summary. Dimension surrogate keys and table refreshes are deterministic; `dim_category.sql` uses the documented default no-supply targets of 4 urban hours and 24 rural hours, while subdivision area classification remains `MIXED` until configured.

| SQL file | Table | Grain |
|---|---|---|
| `sql/dim_subdivision.sql` | `dim_subdivision` (also refreshes `dim_geography` view) | One row per subdivision, including Unallocated |
| `sql/dim_category.sql` | `dim_category` (also refreshes `dim_fault_category` view) | One row per standardized complaint nature |
| `sql/dim_calendar.sql` | `dim_calendar` | One row per calendar date used by a docket |
| `sql/fact_dockets.sql` | `fact_dockets` | One row per canonical valid in-scope docket |
| `sql/fact_feeder_events.sql` | `fact_feeder_events` | One row per eligible nonblank-feeder rolling cluster |
| `sql/agg_daily_service_metrics.sql` | `daily_service_summary` | One row per date, subdivision, and category |

Build from existing PII-free staging with:

```bash
python -m civicpulse.warehouse --build --database data/warehouse/civicpulse.duckdb
```

The loader also executes these files after staging each successful monthly CSV, so the existing single-file and batch CLI paths refresh dimensions, facts, and daily aggregates automatically. The documented 30-minute feeder grouping is by feeder and subdivision, combining consecutive events no more than 30 minutes apart. Closure-threshold semantics for restoration and mixed-subdivision mapping remain configurable client clarifications; no unsupported classifications are inferred.

## Loading docket data

Source PII columns (`CONSUMER_NAME` and `CONTACT`) are dropped immediately after reading and before staging or the PII-free `rejects_dockets` payload.

Task 1 single-month load:

```bash
python -m civicpulse.loader --file data/raw/2025-01.csv
```

Task 4: list monthly CSV exports, check two files, then load full batches:

```bash
python scripts/list_monthly_files.py --input-dir data/raw
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward --limit 2
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse-reverse.duckdb --order reverse
```

Duplicate fact-key check:

```sql
SELECT docket_id, COUNT(*) FROM fact_dockets GROUP BY docket_id HAVING COUNT(*) > 1;
```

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
