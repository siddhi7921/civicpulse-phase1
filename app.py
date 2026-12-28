"""CivicPulse Week 3 Streamlit dashboard.

All KPI calculations are delegated to ``src/civicpulse/measures.py``.
No personal information (e.g., CONSUMER_NAME, CONTACT) is queried, cached,
or displayed anywhere in this application.
"""

from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from civicpulse.measures import (
    get_all_measures,
    get_median_time_to_close,
    get_open_backlog,
    get_p90_time_to_close,
    get_share_closed_within_allowed_time,
    get_volume,
)
from civicpulse.warehouse import DEFAULT_DATABASE, initialize_warehouse

__all__ = [
    "get_all_measures",
    "get_median_time_to_close",
    "get_open_backlog",
    "get_p90_time_to_close",
    "get_share_closed_within_allowed_time",
    "get_volume",
    "main",
]


def _ensure_warehouse(db_path: Path) -> bool:
    """Return True if the DuckDB warehouse exists or can be initialized from raw CSVs."""
    if db_path.is_file():
        return True
    raw_dir = ROOT / "data" / "raw"
    if raw_dir.is_dir() and any(raw_dir.glob("*.csv")):
        from civicpulse import loader

        files = sorted(raw_dir.glob("*.csv"), key=lambda p: p.name)
        loader.load_batch(files, db_path)
        initialize_warehouse(db_path)
        return db_path.is_file()
    return False


def _load_filter_options(connection: duckdb.DuckDBPyConnection) -> dict[str, object]:
    """Load dynamic filter options from PII-free dimension and fact tables."""
    date_bounds = connection.execute(
        "SELECT MIN(CAST(logged_at AS DATE)), MAX(CAST(logged_at AS DATE)) FROM fact_dockets"
    ).fetchone()
    categories = [
        row[0]
        for row in connection.execute(
            "SELECT DISTINCT nature FROM dim_category ORDER BY nature"
        ).fetchall()
    ]
    areas = [
        row[0]
        for row in connection.execute(
            "SELECT DISTINCT area_type FROM dim_subdivision ORDER BY area_type"
        ).fetchall()
    ]
    subdivisions = [
        row[0]
        for row in connection.execute(
            "SELECT DISTINCT subdivision_name FROM dim_subdivision ORDER BY subdivision_name"
        ).fetchall()
    ]
    return {
        "min_date": date_bounds[0] if date_bounds else None,
        "max_date": date_bounds[1] if date_bounds else None,
        "categories": categories,
        "areas": areas,
        "subdivisions": subdivisions,
    }


def _build_ranked_table(
    connection: duckdb.DuckDBPyConnection,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    area: str | None,
    subdivision: str | None,
    group_by: str,
) -> pd.DataFrame:
    """Rank subdivisions or categories using canonical measures per group."""
    rows: list[dict[str, object]] = []
    if group_by == "Subdivision":
        targets = connection.execute(
            "SELECT DISTINCT subdivision_name, area_type FROM dim_subdivision ORDER BY subdivision_name"
        ).fetchall()
        for sub_name, area_type in targets:
            if area and area_type.upper() != area.upper():
                continue
            if subdivision and sub_name.lower() != subdivision.lower():
                continue
            kpis = get_all_measures(
                connection,
                start_date=start_date,
                end_date=end_date,
                category=category,
                area=area,
                subdivision=sub_name,
            )
            if kpis["volume"] == 0:
                continue
            sla = kpis["share_closed_within_allowed_time"]
            rows.append(
                {
                    "Subdivision": sub_name,
                    "Area Type": area_type,
                    "Docket Volume": kpis["volume"],
                    "Open Backlog": kpis["open_backlog"],
                    "Median Close (hrs)": kpis["median_time_to_close_hours"],
                    "P90 Close (hrs)": kpis["p90_time_to_close_hours"],
                    "SLA Share (%)": round(sla * 100.0, 2) if sla is not None else None,
                }
            )
    else:
        targets = [
            row[0]
            for row in connection.execute(
                "SELECT DISTINCT nature FROM dim_category ORDER BY nature"
            ).fetchall()
        ]
        for cat_name in targets:
            if category and cat_name.upper() != category.upper():
                continue
            kpis = get_all_measures(
                connection,
                start_date=start_date,
                end_date=end_date,
                category=cat_name,
                area=area,
                subdivision=subdivision,
            )
            if kpis["volume"] == 0:
                continue
            sla = kpis["share_closed_within_allowed_time"]
            rows.append(
                {
                    "Category": cat_name,
                    "Docket Volume": kpis["volume"],
                    "Open Backlog": kpis["open_backlog"],
                    "Median Close (hrs)": kpis["median_time_to_close_hours"],
                    "P90 Close (hrs)": kpis["p90_time_to_close_hours"],
                    "SLA Share (%)": round(sla * 100.0, 2) if sla is not None else None,
                }
            )
    df = pd.DataFrame(rows)
    if not df.empty:
        df = df.sort_values(by="Docket Volume", ascending=False).reset_index(drop=True)
    return df


def _load_daily_trends(
    connection: duckdb.DuckDBPyConnection,
    *,
    start_date: date | None,
    end_date: date | None,
    category: str | None,
    area: str | None,
    subdivision: str | None,
) -> pd.DataFrame:
    """Query daily docket volume and median close-time trends for charts."""
    dates_sql = """
        SELECT DISTINCT CAST(f.logged_at AS DATE) AS logged_date
        FROM fact_dockets AS f
        JOIN dim_category AS c ON c.category_key = f.category_key
        JOIN dim_subdivision AS g ON g.subdivision_key = f.subdivision_key
        WHERE TRUE
    """
    params: list[object] = []
    if start_date is not None:
        dates_sql += " AND CAST(f.logged_at AS DATE) >= CAST(? AS DATE)"
        params.append(start_date)
    if end_date is not None:
        dates_sql += " AND CAST(f.logged_at AS DATE) <= CAST(? AS DATE)"
        params.append(end_date)
    if category is not None:
        dates_sql += " AND upper(c.nature) = upper(?)"
        params.append(category)
    if area is not None:
        dates_sql += " AND upper(g.area_type) = upper(?)"
        params.append(area)
    if subdivision is not None:
        dates_sql += " AND lower(g.subdivision_name) = lower(?)"
        params.append(subdivision)
    dates_sql += " ORDER BY logged_date"

    trend_rows: list[dict[str, object]] = []
    for (day_val,) in connection.execute(dates_sql, params).fetchall():
        kpis = get_all_measures(
            connection,
            start_date=day_val,
            end_date=day_val,
            category=category,
            area=area,
            subdivision=subdivision,
        )
        sla = kpis["share_closed_within_allowed_time"]
        trend_rows.append(
            {
                "Date": day_val,
                "Docket Volume": kpis["volume"],
                "Median Close Time (hrs)": kpis["median_time_to_close_hours"],
                "SLA Compliance (%)": round(sla * 100.0, 2) if sla is not None else None,
            }
        )
    return pd.DataFrame(trend_rows)


def _has_required_tables(connection: duckdb.DuckDBPyConnection) -> bool:
    """Return True if all core warehouse tables required by the dashboard exist."""
    existing = {
        row[0]
        for row in connection.execute("SHOW TABLES").fetchall()
    }
    required = {"fact_dockets", "dim_category", "dim_subdivision"}
    return required.issubset(existing)


def main() -> None:
    """Render the CivicPulse Week 3 Streamlit dashboard."""
    st.set_page_config(page_title="CivicPulse | SLA Analytics", layout="wide")
    st.title("CivicPulse — Service SLA Analytics")
    st.caption("Vidarbha Urja Vitaran Limited · Week 3 KPI Review")

    db_path = Path(DEFAULT_DATABASE)
    if not _ensure_warehouse(db_path):
        st.warning(
            "DuckDB warehouse not found at `data/warehouse/civicpulse.duckdb`. "
            "Place monthly CSV files in `data/raw/` and run `python pipeline.py` "
            "to populate the warehouse before launching this dashboard."
        )
        return

    connection = duckdb.connect(str(db_path), read_only=True)
    try:
        if not _has_required_tables(connection):
            st.warning(
                "DuckDB warehouse at `data/warehouse/civicpulse.duckdb` is empty or uninitialized "
                "(missing `fact_dockets`, `dim_category`, or `dim_subdivision`). "
                "Place monthly CSV files in `data/raw/` and run `python pipeline.py` to initialize it."
            )
            return
        options = _load_filter_options(connection)

        st.sidebar.header("Filters")
        start_date: date | None = None
        end_date: date | None = None
        min_date = options["min_date"]
        max_date = options["max_date"]
        if min_date is not None and max_date is not None:
            selected_range = st.sidebar.date_input(
                "Date range",
                value=(min_date, max_date),
                min_value=min_date,
                max_value=max_date,
            )
            if isinstance(selected_range, tuple) and len(selected_range) == 2:
                start_date, end_date = selected_range
            elif isinstance(selected_range, date):
                start_date = end_date = selected_range

        category_choice = st.sidebar.selectbox(
            "Category", options=["All", *options["categories"]]
        )
        area_choice = st.sidebar.selectbox(
            "Area Type", options=["All", *options["areas"]]
        )
        subdivision_choice = st.sidebar.selectbox(
            "Subdivision", options=["All", *options["subdivisions"]]
        )

        selected_category = None if category_choice == "All" else category_choice
        selected_area = None if area_choice == "All" else area_choice
        selected_subdivision = None if subdivision_choice == "All" else subdivision_choice

        kpis = get_all_measures(
            connection,
            start_date=start_date,
            end_date=end_date,
            category=selected_category,
            area=selected_area,
            subdivision=selected_subdivision,
        )

        st.subheader("KPI Summary")
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric("Docket Volume", f"{kpis['volume']:,}")
        col2.metric(
            "Median Close Time (hrs)",
            f"{kpis['median_time_to_close_hours']:.2f}"
            if kpis["median_time_to_close_hours"] is not None
            else "N/A",
        )
        col3.metric(
            "P90 Close Time (hrs)",
            f"{kpis['p90_time_to_close_hours']:.2f}"
            if kpis["p90_time_to_close_hours"] is not None
            else "N/A",
        )
        col4.metric("Open Backlog", f"{kpis['open_backlog']:,}")
        col5.metric(
            "SLA Compliance Share (%)",
            f"{kpis['share_closed_within_allowed_time'] * 100.0:.1f}%"
            if kpis["share_closed_within_allowed_time"] is not None
            else "N/A",
        )

        st.subheader("Ranked Breakdown")
        rank_by = st.radio(
            "Group ranking by",
            options=["Subdivision", "Category"],
            horizontal=True,
        )
        ranked_df = _build_ranked_table(
            connection,
            start_date=start_date,
            end_date=end_date,
            category=selected_category,
            area=selected_area,
            subdivision=selected_subdivision,
            group_by=rank_by,
        )
        if ranked_df.empty:
            st.info("No dockets match the selected filters.")
        else:
            st.dataframe(ranked_df, use_container_width=True, hide_index=True)

        st.subheader("Trends")
        trends_df = _load_daily_trends(
            connection,
            start_date=start_date,
            end_date=end_date,
            category=selected_category,
            area=selected_area,
            subdivision=selected_subdivision,
        )
        if trends_df.empty:
            st.info("No time-series data available for the selected filters.")
        else:
            chart_df = trends_df.set_index("Date")
            tcol1, tcol2 = st.columns(2)
            with tcol1:
                st.caption("Daily Docket Volume")
                st.line_chart(chart_df[["Docket Volume"]])
            with tcol2:
                st.caption("Daily Close Time (hrs) & SLA Compliance (%)")
                st.line_chart(
                    chart_df[["Median Close Time (hrs)", "SLA Compliance (%)"]]
                )
    finally:
        connection.close()


if __name__ == "__main__":
    main()
