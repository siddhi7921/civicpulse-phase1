# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. This repository establishes a Python pipeline skeleton, data directory layout, readiness checks for the planned analytics workflow, and a local DuckDB warehouse.

## Repository structure

```text
.
├── data/
├── scripts/list_monthly_files.py
├── sql/                  # Documented DuckDB table build/refresh statements
├── src/civicpulse/
│   ├── dashboard.py      # Dashboard shell using canonical measures
│   ├── loader.py
│   ├── measures.py       # Single-source-of-truth KPI functions
│   └── warehouse.py
├── tests/
├── pipeline.py
└── requirements.txt
```

## Local setup (Python 3.11+)

From repository root:

```bash
python -m pip install -r requirements.txt
python pipeline.py
pytest -v
```

## Canonical KPI measures

All report and dashboard KPI definitions are in `src/civicpulse/measures.py`. Values use the `fact_dockets` grain and resolution durations are in **hours**, consistent with `docs/design.md`. `get_share_closed_within_allowed_time` returns a proportion in `[0.0, 1.0]`; multiply by 100 only when presenting a percentage. Filters (`start_date`, `end_date`, `category`, and `area`) are shared across the five measures.

| Function | Definition |
|---|---|
| `get_volume(...)` | Count of logged docket facts in scope |
| `get_median_time_to_close(...)` | Median resolution hours across closed dockets |
| `get_p90_time_to_close(...)` | Continuous p90 resolution hours across closed dockets |
| `get_open_backlog(...)` | Unresolved docket count (`closed_at IS NULL` or OPEN/PENDING status) |
| `get_share_closed_within_allowed_time(...)` | Eligible closed dockets within their fact's urban/rural SLA target divided by eligible closed dockets; excludes shutdown and un-targeted rows |
| `get_all_measures(...)` | Thin wrapper returning the five measures for the same scope |

Use a DuckDB connection or database file as the first argument. Streamlit dashboard and client review report code should import the canonical implementations rather than reimplementing formulas:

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

For legacy root-level imports, `measures.py` only re-exports `src.civicpulse.measures`.

## SQL warehouse tables

Run `python -m civicpulse.warehouse --build --database data/warehouse/civicpulse.duckdb` to refresh documented SQL tables. SQL files define dimensions, facts, and daily summary. No-Supply default thresholds are 4 urban hours and 24 rural hours; mixed area classification remains `MIXED` until configured. Feeder clusters group eligible No-Supply dockets for the same nonblank feeder and subdivision when consecutive log times are within a 30-minute rolling window.

| SQL file | Output table/view | Grain |
|---|---|---|
| `sql/dim_subdivision.sql` | `dim_subdivision`, `dim_geography` | One row per subdivision |
| `sql/dim_category.sql` | `dim_category`, `dim_fault_category` | One row per standardized nature |
| `sql/dim_calendar.sql` | `dim_calendar` | One row per logged calendar date |
| `sql/fact_dockets.sql` | `fact_dockets` | One row per canonical docket |
| `sql/fact_feeder_events.sql` | `fact_feeder_events` | One row per grouped eligible feeder event |
| `sql/agg_daily_service_metrics.sql` | `daily_service_summary` | One row per date, subdivision, category |

## Loading docket data

PII columns `CONSUMER_NAME` and `CONTACT` are stripped immediately after source read and before sanitized staging and `rejects_dockets`.

Single month:

```bash
python -m civicpulse.loader --file data/raw/2025-01.csv
```

Batch:

```bash
python scripts/list_monthly_files.py --input-dir data/raw
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward --limit 2
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse.duckdb --order forward
python -m civicpulse.loader --input-dir data/raw --database data/warehouse/civicpulse-reverse.duckdb --order reverse
```

## Docker

```bash
docker build -t civicpulse-phase1 .
docker run --rm civicpulse-phase1
```
