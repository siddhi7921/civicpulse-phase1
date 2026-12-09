"""Streamlit dashboard entry point; all KPI calculations live in measures.py."""

from civicpulse.measures import (
    get_all_measures,
    get_median_time_to_close,
    get_open_backlog,
    get_p90_time_to_close,
    get_share_closed_within_allowed_time,
    get_volume,
)


def main() -> None:
    """Render a minimal dashboard shell for future visualizations."""
    import streamlit as st

    st.set_page_config(page_title="CivicPulse | SLA Analytics", layout="wide")
    st.title("CivicPulse — Service SLA Analytics")
    st.subheader("Vidarbha Urja Vitaran Limited")
    st.info("Dashboard measures are provided by the canonical civicpulse.measures module.")
    st.caption("Data Foundation and Service Analytics · Phase 1")


if __name__ == "__main__":
    main()
