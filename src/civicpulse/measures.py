"""Canonical, single-source-of-truth CivicPulse docket KPIs.

Resolution durations are expressed in elapsed hours, matching ``fact_dockets``
and the design document. SLA compliance returns a proportion from 0.0 to 1.0
(not a percentage) and excludes planned-shutdown dockets and rows without a
configured threshold.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Iterator, TypeAlias

import duckdb

logger = logging.getLogger(__name__)
DatabaseSource: TypeAlias = duckdb.DuckDBPyConnection | str | Path | None


@contextmanager
def _connection(source: DatabaseSource) -> Iterator[duckdb.DuckDBPyConnection]:
    """Yield the caller's connection or open/close a connection for a DB path."""
    if isinstance(source, duckdb.DuckDBPyConnection):
        yield source
        return
    if source is None:
        from civicpulse.warehouse import DEFAULT_DATABASE

        path = DEFAULT_DATABASE
    else:
        path = Path(source)
    connection = duckdb.connect(str(path), read_only=True)
    try:
        yield connection
    finally:
        connection.close()


def _filters(
    start_date: date | datetime | str | None,
    end_date: date | datetime | str | None,
    category: str | None,
    area: str | None,
) -> tuple[str, list[object]]:
    """Build shared parameterized scope predicates for docket KPIs."""
    clauses: list[str] = []
    params: list[object] = []
    if start_date is not None:
        clauses.append("CAST(f.logged_at AS DATE) >= CAST(? AS DATE)")
        params.append(start_date)
    if end_date is not None:
        clauses.append("CAST(f.logged_at AS DATE) <= CAST(? AS DATE)")
        params.append(end_date)
    if category is not None:
        clauses.append("upper(c.nature) = upper(?)")
        params.append(category.strip())
    if area is not None:
        clauses.append("(upper(g.area_type) = upper(?) OR lower(g.subdivision_name) = lower(?))")
        params.extend((area.strip(), area.strip()))
    return (" AND ".join(clauses), params)


def _scoped_query(
    source: DatabaseSource,
    expression: str,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    additional_where: str = "TRUE",
    aggregate: str = "count(*)",
) -> object:
    """Run one aggregate on the common fact/category/geography scope."""
    clauses, params = _filters(start_date, end_date, category, area)
    all_clauses = [additional_where]
    if clauses:
        all_clauses.append(clauses)
    sql = f"""SELECT {aggregate} {expression}
              FROM fact_dockets AS f
              JOIN dim_category AS c ON c.category_key = f.category_key
              JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
              LEFT JOIN raw_dockets_stage AS s ON s.docket_id = f.docket_id
              WHERE {' AND '.join(all_clauses)}"""
    with _connection(source) as connection:
        return connection.execute(sql, params).fetchone()[0]


def get_volume(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> int:
    """Return the number of logged fact dockets in the filtered scope."""
    return int(_scoped_query(
        source, "", start_date=start_date, end_date=end_date,
        category=category, area=area,
    ))


def _closed_duration_quantile(
    source: DatabaseSource,
    quantile: float,
    *,
    start_date: date | datetime | str | None,
    end_date: date | datetime | str | None,
    category: str | None,
    area: str | None,
) -> float | None:
    """Return a continuous resolution-hours quantile among closed dockets."""
    value = _scoped_query(
        source, "", start_date=start_date, end_date=end_date,
        category=category, area=area,
        additional_where="f.closed_at IS NOT NULL AND f.resolution_hours IS NOT NULL",
        aggregate="quantile_cont(f.resolution_hours, ?)",
    )
    # DuckDB parameter order follows SQL placeholder order: aggregate comes first.
    # Re-run with aggregate parameter bound before the shared filter parameters.
    if value is not None:
        return float(value)
    clauses, params = _filters(start_date, end_date, category, area)
    where = ["f.closed_at IS NOT NULL", "f.resolution_hours IS NOT NULL"]
    if clauses:
        where.append(clauses)
    sql = f"""SELECT quantile_cont(f.resolution_hours, ?)
              FROM fact_dockets AS f
              JOIN dim_category AS c ON c.category_key = f.category_key
              JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
              LEFT JOIN raw_dockets_stage AS s ON s.docket_id = f.docket_id
              WHERE {' AND '.join(where)}"""
    with _connection(source) as connection:
        result = connection.execute(sql, [quantile, *params]).fetchone()[0]
    return float(result) if result is not None else None


def get_median_time_to_close(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> float | None:
    """Return median elapsed close time in hours, ignoring unresolved dockets."""
    return _closed_duration_quantile(
        source, 0.50, start_date=start_date, end_date=end_date,
        category=category, area=area,
    )


def get_p90_time_to_close(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> float | None:
    """Return the continuous 90th percentile close time in hours."""
    return _closed_duration_quantile(
        source, 0.90, start_date=start_date, end_date=end_date,
        category=category, area=area,
    )


def get_open_backlog(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> int:
    """Count unresolved dockets (no closure timestamp or OPEN/PENDING status)."""
    return int(_scoped_query(
        source, "", start_date=start_date, end_date=end_date,
        category=category, area=area,
        additional_where="(f.closed_at IS NULL OR upper(coalesce(s.status, '')) IN ('OPEN', 'PENDING'))",
    ))


def get_share_closed_within_allowed_time(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> float | None:
    """Return in-SLA closed dockets / eligible closed dockets as a 0..1 share.

    ``fact_dockets.sla_target_hours`` is already selected from dim_category's
    urban/rural target by the warehouse build. Planned-shutdown and un-targeted
    records are excluded from both numerator and denominator.
    """
    clauses, params = _filters(start_date, end_date, category, area)
    where = [
        "f.closed_at IS NOT NULL",
        "f.sla_target_hours IS NOT NULL",
        "NOT f.is_planned_shutdown",
    ]
    if clauses:
        where.append(clauses)
    sql = f"""SELECT count(*) FILTER (WHERE f.resolution_hours <= f.sla_target_hours)::DOUBLE
                     / NULLIF(count(*), 0)
              FROM fact_dockets AS f
              JOIN dim_category AS c ON c.category_key = f.category_key
              JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
              LEFT JOIN raw_dockets_stage AS s ON s.docket_id = f.docket_id
              WHERE {' AND '.join(where)}"""
    with _connection(source) as connection:
        result = connection.execute(sql, params).fetchone()[0]
    return float(result) if result is not None else None


def get_all_measures(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
) -> dict[str, int | float | None]:
    """Conveniently return all five canonical measures for one filter scope."""
    filters = {"start_date": start_date, "end_date": end_date, "category": category, "area": area}
    return {
        "volume": get_volume(source, **filters),
        "median_time_to_close_hours": get_median_time_to_close(source, **filters),
        "p90_time_to_close_hours": get_p90_time_to_close(source, **filters),
        "open_backlog": get_open_backlog(source, **filters),
        "share_closed_within_allowed_time": get_share_closed_within_allowed_time(source, **filters),
    }


def run() -> None:
    """Pipeline-compatible readiness message; use KPI functions with a DB source."""
    logger.info("Canonical CivicPulse volume, closure-time, backlog, and SLA KPIs are ready.")
