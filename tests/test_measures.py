"""Hand-calculated tests for the centralized CivicPulse KPI functions."""

from __future__ import annotations

import ast
import sys
from datetime import date
from pathlib import Path

import duckdb
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from civicpulse.measures import (
    get_all_measures,
    get_median_time_to_close,
    get_open_backlog,
    get_p90_time_to_close,
    get_share_closed_within_allowed_time,
    get_volume,
)


@pytest.fixture
def metrics_connection():
    connection = duckdb.connect(":memory:")
    connection.execute(
        "CREATE TABLE dim_category(category_key INTEGER, nature VARCHAR, urban_sla_hours DOUBLE, rural_sla_hours DOUBLE)"
    )
    connection.execute("CREATE TABLE dim_subdivision(subdivision_key INTEGER, subdivision_name VARCHAR, area_type VARCHAR)")
    connection.execute(
        """CREATE TABLE fact_dockets(
        docket_id VARCHAR, date_key INTEGER, subdivision_key INTEGER, category_key INTEGER,
        logged_at TIMESTAMP, closed_at TIMESTAMP, resolution_hours DOUBLE,
        sla_target_hours DOUBLE, is_planned_shutdown BOOLEAN)"""
    )
    connection.execute("CREATE TABLE raw_dockets_stage(docket_id VARCHAR, status VARCHAR)")
    connection.executemany(
        "INSERT INTO dim_category VALUES (?, ?, ?, ?)",
        [(1, "NO SUPPLY", 4.0, 24.0), (2, "VOLTAGE", 2.0, 2.0)],
    )
    connection.executemany(
        "INSERT INTO dim_subdivision VALUES (?, ?, ?)",
        [(1, "Metro", "URBAN"), (2, "Rural North", "RURAL")],
    )
    rows = [
        ("A", 1, 1, 1, "2025-01-01 09:00:00", "2025-01-01 10:00:00", 1.0, 4.0, False, "CLOSED"),
        ("B", 2, 1, 1, "2025-01-02 09:00:00", "2025-01-02 15:00:00", 6.0, 4.0, False, "CLOSED"),
        ("C", 3, 2, 1, "2025-01-03 09:00:00", "2025-01-03 21:00:00", 12.0, 24.0, False, "CLOSED"),
        ("D", 4, 2, 1, "2025-01-04 09:00:00", "2025-01-05 15:00:00", 30.0, 24.0, False, "CLOSED"),
        ("E", 5, 1, 2, "2025-01-05 09:00:00", "2025-01-05 12:00:00", 3.0, 2.0, False, "CLOSED"),
        ("F", 6, 2, 1, "2025-01-06 09:00:00", None, None, 24.0, False, "OPEN"),
    ]
    connection.executemany("INSERT INTO fact_dockets VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [row[:9] for row in rows])
    connection.executemany("INSERT INTO raw_dockets_stage VALUES (?, ?)", [(row[0], row[9]) for row in rows])
    yield connection
    connection.close()


def test_five_kpis_match_hand_calculated_values(metrics_connection) -> None:
    # Closed durations sorted in hours: [1, 3, 6, 12, 30]. Median = 6;
    # continuous p90 position is 3.6, so p90 = 12 + .6*(30-12) = 22.8.
    # Six logged dockets, one open/unresolved docket. SLA passes A and C only:
    # 2 passes / 5 eligible closed dockets = 0.4.
    assert get_volume(metrics_connection) == 6
    assert get_median_time_to_close(metrics_connection) == pytest.approx(6.0)
    assert get_p90_time_to_close(metrics_connection) == pytest.approx(22.8)
    assert get_open_backlog(metrics_connection) == 1
    assert get_share_closed_within_allowed_time(metrics_connection) == pytest.approx(0.4)


def test_all_five_measures_share_date_category_and_area_filters(metrics_connection) -> None:
    # Jan 1-3: durations [1, 6, 12], median 6, p90 10.8; 3 dockets,
    # no backlog, and 2/3 closures within SLA. NO SUPPLY has [1, 6, 12, 30],
    # median 9, p90 24.6, one unresolved of five, and 2/4 SLA passes.
    # URBAN has [1, 3, 6], median 3, p90 5.4, and 1/3 SLA passes.
    date_scope = get_all_measures(metrics_connection, start_date="2025-01-01", end_date="2025-01-03")
    assert date_scope == pytest.approx({
        "volume": 3, "median_time_to_close_hours": 6.0,
        "p90_time_to_close_hours": 10.8, "open_backlog": 0,
        "share_closed_within_allowed_time": 2 / 3,
    })
    category_scope = get_all_measures(metrics_connection, category="NO SUPPLY")
    assert category_scope == pytest.approx({
        "volume": 5, "median_time_to_close_hours": 9.0,
        "p90_time_to_close_hours": 24.6, "open_backlog": 1,
        "share_closed_within_allowed_time": 0.5,
    })
    area_scope = get_all_measures(metrics_connection, area="URBAN")
    assert area_scope == pytest.approx({
        "volume": 3, "median_time_to_close_hours": 3.0,
        "p90_time_to_close_hours": 5.4, "open_backlog": 0,
        "share_closed_within_allowed_time": 1 / 3,
    })
    # Date + category + rural subdivision leaves docket C: 12 h, within 24 h.
    filters = {
        "start_date": date(2025, 1, 1), "end_date": date(2025, 1, 3),
        "category": "NO SUPPLY", "area": "RURAL",
    }
    assert get_volume(metrics_connection, **filters) == 1
    assert get_median_time_to_close(metrics_connection, **filters) == pytest.approx(12.0)
    assert get_p90_time_to_close(metrics_connection, **filters) == pytest.approx(12.0)
    assert get_open_backlog(metrics_connection, **filters) == 0
    assert get_share_closed_within_allowed_time(metrics_connection, **filters) == pytest.approx(1.0)
    assert get_volume(metrics_connection, subdivision="Metro") == 3


def test_no_duplicate_kpi_definitions_outside_canonical_module() -> None:
    """Guard against reintroducing KPI definitions in dashboard/report modules."""
    kpi_names = {
        "get_volume", "get_median_time_to_close", "get_p90_time_to_close",
        "get_open_backlog", "get_share_closed_within_allowed_time",
    }
    for path in ROOT.rglob("*.py"):
        if path == ROOT / "src/civicpulse/measures.py" or "tests" in path.parts:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        assert not (kpi_names & {
            node.name for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }), f"Duplicate KPI function definition found in {path}"
        if "dashboard" in path.name or "report" in str(path).lower():
            imported = {
                alias.name for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)
                and node.module and node.module.endswith("measures") for alias in node.names
            }
            assert kpi_names.issubset(imported), f"{path} should import canonical KPIs"
