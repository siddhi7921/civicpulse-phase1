# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. The project keeps raw source data local, stages sanitized monthly docket records, and stores the warehouse in DuckDB.

## Repository structure

```text
.
├── data/
│   ├── raw/          # Local source dockets; never commit source data
│   ├── staging/      # PII-free Parquet staging
│   └── warehouse/    # DuckDB warehouse artifacts
├── src/civicpulse/
│   ├── checks.py     # Pandera schemas and reason-coded row checks
│   ├── dashboard.py  # Streamlit dashboard
│   ├── loader.py     # Monthly CSV -> Parquet staging
│   ├── measures.py   # Service measure definitions
│   └── warehouse.py  # DuckDB schema and persistence helpers
├── tests/test_pipeline.py
├── pipeline.py       # CLI entrypoint
├── requirements.txt
└── Dockerfile
```

## Local setup (Python 3.11+)

```bash
python -m venv .venv
# Activate the virtual environment, then:
python -m pip install --upgrade pip
pip install -r requirements.txt
pytest
```

## Day 9 monthly ETL

Place source monthly CSV files in the ignored `data/raw/` directory. Load one month or all available CSVs with:

```bash
python pipeline.py --month 2025_11
python pipeline.py
```

The loader hashes exact source bytes, removes `CONSUMER_NAME` and `CONTACT` immediately after reading, validates and normalizes allow-listed fields, resolves duplicate docket IDs deterministically, writes PII-free Parquet to `data/staging/`, and persists staging, rejects, and an audit log in `data/warehouse/civicpulse.duckdb`. Identical `(month_key, file_checksum)` reruns are recorded as `NO_OP`. Every successful load enforces `rows_read = rows_loaded + rows_set_aside`.

The supplied specification does not enumerate all canonical category and subdivision names. Supply confirmed names via `CIVICPULSE_CATEGORIES` and `CIVICPULSE_SUBDIVISIONS` (comma-separated) to configure those vocabularies; no unconfirmed mappings are assumed. This Day 9 step initializes the documented DuckDB schema; population of downstream dimensions and facts is outside the monthly loader scope.

Raw source CSVs and generated Parquet/database files must remain local and are gitignored.

## Docker

```bash
docker build -t civicpulse-phase1 .
docker run --rm civicpulse-phase1
```

## Git branching and pull request workflow

1. Start from the up-to-date `main` branch.
2. Create a focused feature branch.
3. Run `python pipeline.py` and `pytest`.
4. Commit and push the changes, then open a pull request targeting `main`.

## Team Role Allocation

| Role               | Responsibilities                                                        | Assigned Member |
| ------------------ | ----------------------------------------------------------------------- | --------------- |
| Loader             | Raw monthly ingestion, PII stripping, Parquet staging                   | Siddhinath      |
| Checks             | Pandera schema validation, row-check reason codes                       | Manali          |
| Warehouse          | DuckDB fact, dimension, daily tables, idempotency                       | Siddhinath      |
| Measures           | Feeder-fault grouping, urban vs. rural SLA, median/p90, backlog metrics | Harshini        |
| Dashboard & Report | Live Streamlit app, management findings report                          | Piyush          |
