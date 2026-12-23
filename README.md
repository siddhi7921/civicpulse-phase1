# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. This repository establishes a Python pipeline skeleton, data directory layout, readiness checks for the planned analytics workflow, and a local DuckDB warehouse.

## Repository structure

```text
.
├── data/
├── scripts/list_monthly_files.py
├── sql/                  # Documented DuckDB table build/refresh statements
├── src/civicpulse/
│   ├── dashboard.py      # Dashboard shell consuming canonical measures
│   ├── loader.py
│   ├── measures.py       # Single-source-of-truth KPI functions
│   └── warehouse.py
├── tests/
├── pipeline.py           # One-command end-to-end rebuild
└── requirements.txt
```

## Quickstart & Reproducibility

Teammates cloning this repository will see only `.gitkeep` placeholders inside `data/raw/`, `data/staging/`, and `data/warehouse/` (raw CSVs, staging files, and DuckDB binaries are gitignored to prevent PII such as `CONSUMER_NAME` and `CONTACT` from being committed).

1. **Install dependencies:**
   ```bash
   python -m pip install -r requirements.txt
   ```
2. **Place the 12 monthly source CSV files** into `data/raw/` (e.g., `2025-01.csv` through `2025-12.csv`).
3. **Build and populate the DuckDB warehouse** (`data/warehouse/civicpulse.duckdb`):
   ```bash
   python pipeline.py
   python -m civicpulse.loader --input-dir data/raw
   python -m civicpulse.warehouse --build --database data/warehouse/civicpulse.duckdb
   ```
   `python pipeline.py` runs the full one-command rebuild end to end (loads all `*.csv` files in `data/raw/` in filename order, writes sanitized staging/reject/audit data, and refreshes the documented SQL tables). If no raw CSVs are present, it initializes an empty warehouse rather than introducing sample consumer data. For an alternate directory or DB path, use `python pipeline.py --raw-dir PATH --database PATH`.
4. **Reproduce the 5 Week 3 KPI review figures** via `src/civicpulse/measures.py` (see [docs/measures.md](docs/measures.md) for the full sign-off specification):
   ```bash
   python -c "import sys; sys.path.insert(0, 'src'); from civicpulse.measures import get_all_measures; print(get_all_measures('data/warehouse/civicpulse.duckdb'))"
   ```
5. **Run the test suite:**
   ```bash
   pytest -v
   ```

See [the PII boundary and clean rebuild verification note](docs/pii_and_rebuild_check.md) for the BRD fields checked and test coverage.

## Canonical KPI measures

All report and dashboard KPI definitions are in `src/civicpulse/measures.py`. Resolution duration uses **hours**, consistent with `fact_dockets` and `docs/design.md`. `get_share_closed_within_allowed_time` returns a proportion from 0.0 to 1.0; multiply by 100 for display as a percentage. All five metrics accept `start_date`, `end_date`, `category`, `area`, and `subdivision` filters.

| Function | Definition |
|---|---|
| `get_volume(...)` | Count of logged docket facts in scope |
| `get_median_time_to_close(...)` | Median close duration (hours), closed dockets only |
| `get_p90_time_to_close(...)` | Continuous p90 close duration (hours), closed dockets only |
| `get_open_backlog(...)` | Unresolved docket count (`closed_at IS NULL` or OPEN/PENDING status) |
| `get_share_closed_within_allowed_time(...)` | Closed in-scope dockets within their `dim_category` urban/rural target divided by eligible closed dockets; excludes shutdown and unclassified-area rows |
| `get_all_measures(...)` | Thin wrapper returning the five measures for the same scope |

Use a DuckDB connection or database-file path as the first argument. Streamlit dashboard and client review report code should import the canonical implementations:

```python
from civicpulse.measures import get_all_measures

metrics = get_all_measures(
    "data/warehouse/civicpulse.duckdb",
    start_date="2025-01-01",
    end_date="2025-12-31",
    category="NO SUPPLY",
    area="URBAN",
)
```

The repository-root `measures.py` exists only as a compatibility re-export.

## SQL warehouse tables

Run the SQL-file-driven build from existing PII-free staging with:

```bash
python -m civicpulse.warehouse --build --database data/warehouse/civicpulse.duckdb
```

The loader runs the same SQL in dependency order after each successful monthly load. No-Supply defaults are 4 urban hours and 24 rural hours. Subdivision area remains `MIXED` until client mapping is configured. Eligible nonblank-feeder No-Supply dockets cluster by feeder and subdivision when consecutive logs are within the documented 30-minute rolling window; unresolved restoration-threshold questions remain unassumed.

| SQL file | Output table/view | Grain |
|---|---|---|
| `sql/dim_subdivision.sql` | `dim_subdivision`, `dim_geography` | One row per subdivision |
| `sql/dim_category.sql` | `dim_category`, `dim_fault_category` | One row per standardized nature |
| `sql/dim_calendar.sql` | `dim_calendar` | One row per logged calendar date |
| `sql/fact_dockets.sql` | `fact_dockets` | One row per canonical valid in-scope docket |
| `sql/fact_feeder_events.sql` | `fact_feeder_events` | One row per grouped eligible feeder event |
| `sql/agg_daily_service_metrics.sql` | `daily_service_summary` | One row per date, subdivision, and category |

## Loading docket data

PII columns are stripped immediately after source read and before sanitized staging and `rejects_dockets`.

```bash
python -m civicpulse.loader --file data/raw/2025-01.csv
python scripts/list_monthly_files.py --input-dir data/raw
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward --limit 2
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse-reverse.duckdb --order reverse
```

## Running the Streamlit Dashboard

Launch the Week 3 KPI dashboard (powered by `src/civicpulse/measures.py` and `data/warehouse/civicpulse.duckdb`):

```bash
streamlit run app.py
```

If `data/warehouse/civicpulse.duckdb` does not exist yet, `app.py` automatically loads any monthly CSVs present in `data/raw/` or displays setup instructions without crashing.

## Docker

```bash
docker build -t civicpulse-phase1 .
docker run --rm civicpulse-phase1
```
