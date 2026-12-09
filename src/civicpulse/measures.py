"""Canonical, single-source-of-truth CivicPulse docket KPIs.

Resolution durations are in elapsed hours, matching ``fact_dockets`` and
``docs/design.md``. SLA compliance returns a proportion from 0.0 to 1.0 and
excludes planned-shutdown dockets and rows without a configured area target.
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
    """Yield the caller's connection or open and close a read-only DB connection."""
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
    subdivision: str | None,
) -> tuple[str, list[object]]:
    """Return shared parameterized scope filters for all docket measures."""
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
        clauses.append("upper(g.area_type) = upper(?)")
        params.append(area.strip())
    if subdivision is not None:
        clauses.append("lower(g.subdivision_name) = lower(?)")
        params.append(subdivision.strip())
    return " AND ".join(clauses), params


@contextmanager
def _scoped_query(
    source: DatabaseSource,
    aggregate_sql: str,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
    additional_where: str = "TRUE",
    aggregate_params: list[object] | None = None,
) -> Iterator[duckdb.DuckDBPyConnection]:
    """Yield a connection with the parameterized common-scope query executed."""
    conditions, filter_params = _filters(start_date, end_date, category, area, subdivision)
    where = [additional_where]
    if conditions:
        where.append(conditions)
    sql = f"""SELECT {aggregate_sql}
              FROM fact_dockets AS f
              JOIN dim_category AS c ON c.category_key = f.category_key
              JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
              LEFT JOIN raw_dockets_stage AS s ON s.docket_id = f.docket_id
              WHERE {' AND '.join(where)}"""
    with _connection(source) as connection:
        connection.execute(sql, [*(aggregate_params or []), *filter_params])
        yield connection


def _scalar(
    source: DatabaseSource,
    aggregate_sql: str,
    *,
    start_date: date | datetime | str | None,
    end_date: date | datetime | str | None,
    category: str | None,
    area: str | None,
    subdivision: str | None,
    additional_where: str = "TRUE",
    aggregate_params: list[object] | None = None,
) -> object:
    """Execute a common-scope aggregate and return its scalar result."""
    with _scoped_query(
        source, aggregate_sql, start_date=start_date, end_date=end_date,
        category=category, area=area, subdivision=subdivision,
        additional_where=additional_where, aggregate_params=aggregate_params,
    ) as connection:
        return connection.fetchone()[0]


def _common_filters(
    start_date: date | datetime | str | None,
    end_date: date | datetime | str | None,
    category: str | None,
    area: str | None,
    subdivision: str | None,
) -> dict[str, object]:
    """Collect keyword arguments shared by each public metric query."""
    return {
        "start_date": start_date,
        "end_date": end_date,
        "category": category,
        "area": area,
        "subdivision": subdivision,
    }


def get_volume(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> int:
    """Return the number of logged docket facts in the selected scope."""
    return int(_scalar(source, "count(*)", **_common_filters(start_date, end_date, category, area, subdivision)))


def _closed_duration_quantile(
    source: DatabaseSource,
    quantile: float,
    *,
    start_date: date | datetime | str | None,
    end_date: date | datetime | str | None,
    category: str | None,
    area: str | None,
    subdivision: str | None,
) -> float | None:
    """Return a continuous closed-docket resolution-hours quantile."""
    value = _scalar(
        source, "quantile_cont(f.resolution_hours, ?)",
        **_common_filters(start_date, end_date, category, area, subdivision),
        additional_where="f.closed_at IS NOT NULL AND f.resolution_hours IS NOT NULL",
        aggregate_params=[quantile],
    )
    return float(value) if value is not None else None


def get_median_time_to_close(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> float | None:
    """Return median elapsed close time in hours among closed dockets only."""
    return _closed_duration_quantile(
        source, 0.50, start_date=start_date, end_date=end_date,
        category=category, area=area, subdivision=subdivision,
    )


def get_p90_time_to_close(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> float | None:
    """Return continuous p90 elapsed close time in hours among closed dockets."""
    return _closed_duration_quantile(
        source, 0.90, start_date=start_date, end_date=end_date,
        category=category, area=area, subdivision=subdivision,
    )


def get_open_backlog(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> int:
    """Count unresolved dockets with no closure timestamp or OPEN/PENDING status."""
    return int(_scalar(
        source, "count(*)", **_common_filters(start_date, end_date, category, area, subdivision),
        additional_where="(f.closed_at IS NULL OR upper(coalesce(s.status, '')) IN ('OPEN', 'PENDING'))",
    ))


def get_share_closed_within_allowed_time(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> float | None:
    """Return within-SLA closed dockets divided by eligible closed dockets.

    This is a proportion (0.0–1.0), not a percent. The threshold is looked up
    from ``dim_category`` using the subdivision's ``area_type``; planned
    shutdown and unclassified-area rows are excluded from numerator/denominator.
    """
    allowed_hours = "CASE upper(g.area_type) WHEN 'URBAN' THEN c.urban_sla_hours WHEN 'RURAL' THEN c.rural_sla_hours END"
    value = _scalar(
        source,
        f"count(*) FILTER (WHERE f.resolution_hours <= {allowed_hours})::DOUBLE / NULLIF(count(*), 0)",
        **_common_filters(start_date, end_date, category, area, subdivision),
        additional_where=(
            "f.closed_at IS NOT NULL AND f.resolution_hours IS NOT NULL "
            f"AND {allowed_hours} IS NOT NULL AND NOT f.is_planned_shutdown"
        ),
    )
    return float(value) if value is not None else None


def get_all_measures(
    source: DatabaseSource = None,
    *,
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    category: str | None = None,
    area: str | None = None,
    subdivision: str | None = None,
) -> dict[str, int | float | None]:
    """Return the five canonical measures for one shared filter scope."""
    filters = _common_filters(start_date, end_date, category, area, subdivision)
    return {
        "volume": get_volume(source, **filters),
        "median_time_to_close_hours": get_median_time_to_close(source, **filters),
        "p90_time_to_close_hours": get_p90_time_to_close(source, **filters),
        "open_backlog": get_open_backlog(source, **filters),
        "share_closed_within_allowed_time": get_share_closed_within_allowed_time(source, **filters),
    }


def run() -> None:
    """Pipeline-compatible readiness message for the canonical KPI module."""
    logger.info("Canonical CivicPulse volume, closure-time, backlog, and SLA KPIs are ready.")
