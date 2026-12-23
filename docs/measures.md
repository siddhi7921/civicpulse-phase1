# Canonical KPI Measures — Sign-Off Specification

**Client:** Vidarbha Urja Vitaran Limited (Prakash Deshmukh)  
**Phase:** Week 3 Deliverables — CivicPulse Phase 1  
**Source of Truth:** `src/civicpulse/measures.py`

> All dashboard, client review, and reporting modules import these five canonical functions from `civicpulse.measures`. No duplicate KPI definitions are permitted elsewhere in the repository.

---

## Shared Filter Scope

Every measure accepts a DuckDB connection or database file path (`source: DatabaseSource = None`, defaulting to `data/warehouse/civicpulse.duckdb`) and the same five optional keyword-only filters:

| Parameter | Type | SQL Filter Clause | Notes |
|---|---|---|---|
| `start_date` | `date \| datetime \| str \| None` | `CAST(f.logged_at AS DATE) >= CAST(? AS DATE)` | Inclusive lower bound on docket log date. |
| `end_date` | `date \| datetime \| str \| None` | `CAST(f.logged_at AS DATE) <= CAST(? AS DATE)` | Inclusive upper bound on docket log date. |
| `category` | `str \| None` | `upper(c.nature) = upper(?)` | Case-insensitive match on trimmed `dim_category.nature`. |
| `area` | `str \| None` | `upper(g.area_type) = upper(?)` | Case-insensitive match on trimmed `dim_subdivision.area_type` (e.g., `URBAN`, `RURAL`, `MIXED`). |
| `subdivision` | `str \| None` | `lower(g.subdivision_name) = lower(?)` | Case-insensitive match on trimmed `dim_subdivision.subdivision_name`. |

All queries join:

```sql
FROM fact_dockets AS f
JOIN dim_category AS c ON c.category_key = f.category_key
JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
LEFT JOIN raw_dockets_stage AS s ON s.docket_id = f.docket_id
```

---

## SLA Threshold Constants

Configured in `sql/dim_category.sql` (sourced from `project_spec.md` defaults):

| Category Pattern (`nature`) | Urban SLA Target (`urban_sla_hours`) | Rural SLA Target (`rural_sla_hours`) | Unclassified / `MIXED` Area |
|---|---:|---:|---|
| `LIKE '%NO SUPPLY%'` | **4.00 hours** | **24.00 hours** | Excluded (`NULL`) |
| Other categories | `NULL` | `NULL` | Excluded (`NULL`) |

---

## Measure Definitions

### 1. Volume (`volume`)

- **Python signature:**
  ```python
  def get_volume(
      source: DatabaseSource = None,
      *,
      start_date: date | datetime | str | None = None,
      end_date: date | datetime | str | None = None,
      category: str | None = None,
      area: str | None = None,
      subdivision: str | None = None,
  ) -> int
  ```
- **SQL/DuckDB formula:**
  ```sql
  count(*)
  ```
- **Inclusion/exclusion rules:** Counts all valid in-scope logged docket rows in `fact_dockets` matching the shared filters (both open and closed dockets are included).

---

### 2. Median Close Time (`median_time_to_close_hours`)

- **Python signature:**
  ```python
  def get_median_time_to_close(
      source: DatabaseSource = None,
      *,
      start_date: date | datetime | str | None = None,
      end_date: date | datetime | str | None = None,
      category: str | None = None,
      area: str | None = None,
      subdivision: str | None = None,
  ) -> float | None
  ```
- **SQL/DuckDB formula:**
  ```sql
  quantile_cont(f.resolution_hours, 0.50)
  ```
- **Units:** Elapsed **hours** (`resolution_hours` in `fact_dockets`).
- **Inclusion/exclusion rules:** Closed dockets only (`f.closed_at IS NOT NULL AND f.resolution_hours IS NOT NULL`). Returns `None` if no closed dockets match the scope.

---

### 3. P90 Close Time (`p90_time_to_close_hours`)

- **Python signature:**
  ```python
  def get_p90_time_to_close(
      source: DatabaseSource = None,
      *,
      start_date: date | datetime | str | None = None,
      end_date: date | datetime | str | None = None,
      category: str | None = None,
      area: str | None = None,
      subdivision: str | None = None,
  ) -> float | None
  ```
- **SQL/DuckDB formula:**
  ```sql
  quantile_cont(f.resolution_hours, 0.90)
  ```
- **Units:** Elapsed **hours** (`resolution_hours` in `fact_dockets`).
- **Inclusion/exclusion rules:** Closed dockets only (`f.closed_at IS NOT NULL AND f.resolution_hours IS NOT NULL`). Uses DuckDB's continuous linear-interpolation quantile. Returns `None` if no closed dockets match the scope.

---

### 4. Open Backlog (`open_backlog`)

- **Python signature:**
  ```python
  def get_open_backlog(
      source: DatabaseSource = None,
      *,
      start_date: date | datetime | str | None = None,
      end_date: date | datetime | str | None = None,
      category: str | None = None,
      area: str | None = None,
      subdivision: str | None = None,
  ) -> int
  ```
- **SQL/DuckDB formula:**
  ```sql
  count(*)
  ```
- **Inclusion/exclusion rules:** Counts unresolved dockets where:
  ```sql
  (f.closed_at IS NULL OR upper(coalesce(s.status, '')) IN ('OPEN', 'PENDING'))
  ```

---

### 5. SLA Share (`share_closed_within_allowed_time`)

- **Python signature:**
  ```python
  def get_share_closed_within_allowed_time(
      source: DatabaseSource = None,
      *,
      start_date: date | datetime | str | None = None,
      end_date: date | datetime | str | None = None,
      category: str | None = None,
      area: str | None = None,
      subdivision: str | None = None,
  ) -> float | None
  ```
- **SQL/DuckDB formula:**
  ```sql
  count(*) FILTER (WHERE f.resolution_hours <= allowed_hours)::DOUBLE / NULLIF(count(*), 0)
  ```
  where:
  ```sql
  allowed_hours = CASE upper(g.area_type)
      WHEN 'URBAN' THEN c.urban_sla_hours
      WHEN 'RURAL' THEN c.rural_sla_hours
  END
  ```
- **Units:** Proportion from **`0.0` to `1.0`** (multiply by `100` for percentage display).
- **Inclusion/exclusion rules:** Eligible closed dockets only:
  ```sql
  f.closed_at IS NOT NULL
  AND f.resolution_hours IS NOT NULL
  AND allowed_hours IS NOT NULL
  AND NOT f.is_planned_shutdown
  ```
  Planned-shutdown dockets and rows without a configured `URBAN`/`RURAL` SLA target (such as `MIXED` area subdivisions) are excluded from both numerator and denominator. Returns `None` if zero eligible closed dockets match.

---

## Convenience Wrapper

`get_all_measures(...)` returns all five measures in a single dictionary for the same filter scope:

```python
{
    "volume": int,
    "median_time_to_close_hours": float | None,
    "p90_time_to_close_hours": float | None,
    "open_backlog": int,
    "share_closed_within_allowed_time": float | None,
}
```
