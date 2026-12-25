# Week 3 - KPI Review Figures

## Dataset and reporting period

- Dataset: VUVL dockets, November 2025 to October 2026
- Database: `data/warehouse/civicpulse.duckdb`
- Reporting period: 2025-11-01 to 2026-10-31
- Category filter: All
- Area filter: All
- Subdivision filter: All

## Verified KPI figures

| Measure | Exact SQL value | Dashboard display |
|---|---:|---:|
| Docket Volume | 27208 | 27,208 |
| Median Close Time | 12.9167 hours | 12.92 hours |
| P90 Close Time | 147.032 hours | 147.03 hours |

## Reproducing SQL query

```sql
SELECT
    COUNT(*) AS docket_volume,

    QUANTILE_CONT(f.resolution_hours, 0.50)
        FILTER (
            WHERE f.closed_at IS NOT NULL
            AND f.resolution_hours IS NOT NULL
        ) AS median_close_time_hours,

    QUANTILE_CONT(f.resolution_hours, 0.90)
        FILTER (
            WHERE f.closed_at IS NOT NULL
            AND f.resolution_hours IS NOT NULL
        ) AS p90_close_time_hours

FROM fact_dockets AS f
JOIN dim_category AS c
    ON c.category_key = f.category_key
JOIN dim_subdivision AS g
    ON g.subdivision_key = f.subdivision_key

WHERE CAST(f.logged_at AS DATE)
    BETWEEN DATE '2025-11-01' AND DATE '2026-10-31';
```

## Verification

Executed against the local DuckDB warehouse.

The query returned:

- Docket Volume: 27208
- Median Close Time: 12.9167 hours
- P90 Close Time: 147.032 hours

All three values match the dashboard figures after display rounding.
