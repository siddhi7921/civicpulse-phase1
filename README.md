<div align="center">

# CivicPulse — Phase 1

**Power-outage SLA analytics & zero-PII data foundation for Vidarbha Urja Vitaran Limited (VUVL), Nagpur.**

[![Live Dashboard](https://img.shields.io/badge/Live%20Dashboard-civicpulse--phase1.streamlit.app-FF4B4B?style=for-the-badge&logo=streamlit&logoColor=white)](https://civicpulse-phase1.streamlit.app/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![DuckDB](https://img.shields.io/badge/DuckDB-Star%20Schema-FFF000?style=for-the-badge&logo=duckdb&logoColor=black)](https://duckdb.org/)
[![Pandas](https://img.shields.io/badge/Pandas-ETL%20%26%20Checks-150458?style=for-the-badge&logo=pandas&logoColor=white)](https://pandas.pydata.org/)
[![Pytest](https://img.shields.io/badge/Tests-Pytest-0A9EDC?style=for-the-badge&logo=pytest&logoColor=white)](https://pytest.org/)

### [Open Live Dashboard →](https://civicpulse-phase1.streamlit.app/)

</div>

---

## Primary Client Question

> *"Are rural consumers waiting longer for restoration than the standard allows, in which subdivisions, and is the gap with urban consumers widening?"*

**CivicPulse Phase 1** transforms 12 months of raw electricity complaint dockets (`2025_11` to `2026_10`, ~36,518 rows) into a reproducible, PII-free DuckDB warehouse, a single canonical KPI module (`src/civicpulse/measures.py`), and an interactive Streamlit dashboard.

---

## Architecture

```mermaid
flowchart LR
    A[Monthly CSVs / raw.zip] --> B[pipeline.py]
    B --> C[PII Stripper & Normalizer]
    C --> D[Data Quality Checks & Quarantine]
    D --> E[DuckDB Star Schema]
    E --> F[src/civicpulse/measures.py]
    F --> G[Streamlit Dashboard]
    F --> H[report/findings.md]
```

### Interactive Data Source Modes (`app.py`)
The live dashboard works out of the box on **Streamlit Community Cloud** with zero committed consumer data:
1. **Upload `raw.zip` or monthly CSVs** directly in the sidebar (processed in a temp directory with PII stripped on ingest).
2. **Local DuckDB warehouse** (`data/warehouse/civicpulse.duckdb`) when present and initialized.
3. **Built-in Demo Dataset Fallback** — automatically loads a 4-month synthetic dataset through the real `pipeline.py` so evaluators can explore every filter, KPI, table, and chart immediately.

---

## Five Canonical KPIs (`measures.py`)

Every metric in the dashboard, client review, and report is imported from `src/civicpulse/measures.py` (no duplicate SQL):

| Measure | Function | Definition |
| :--- | :--- | :--- |
| **Volume** | `get_volume()` | Count of all valid in-scope logged dockets matching active filters. |
| **Median Close Time** | `get_median_time_to_close()` | `quantile_cont(resolution_hours, 0.50)` for closed dockets (hours). |
| **P90 Close Time** | `get_p90_time_to_close()` | `quantile_cont(resolution_hours, 0.90)` for closed dockets (hours). |
| **Open Backlog** | `get_open_backlog()` | Unresolved dockets (`closed_at IS NULL` or `OPEN` / `PENDING`). |
| **SLA Share** | `get_share_closed_within_allowed_time()` | % closed within **4.00h Urban / 24.00h Rural** (`NO SUPPLY`); planned shutdowns excluded. |

---

## Quickstart (Local)

```bash
# 1. Clone the repository
git clone https://github.com/siddhi7921/civicpulse-phase1.git
cd civicpulse-phase1

# 2. Install dependencies
pip install -r requirements.txt

# 3. Rebuild the warehouse from local raw CSVs (in data/raw/)
python pipeline.py

# 4. Run the automated test suite
python -m pytest -v

# 5. Launch the interactive dashboard
streamlit run app.py
```

To auto-fill the management findings report once `data/warehouse/civicpulse.duckdb` is populated:
```bash
python scripts/generate_report_metrics.py
```

---

## Repository Structure

```text
civicpulse-phase1/
├── app.py                              # Streamlit dashboard (upload / local DB / demo fallback)
├── pipeline.py                         # One-command CLI & programmatic rebuild (run_pipeline)
├── measures.py                         # Re-export of canonical KPI functions
├── src/civicpulse/                     # Loader, checks, warehouse, and measures package
├── sql/                                # DuckDB star-schema & dimension SQL scripts
├── scripts/generate_report_metrics.py  # Auto-populates report/findings.md KPI tables
├── report/findings.md                  # Management Findings Report for VUVL
├── docs/                               # Spec, design, measures, BRD questions & PII checks
├── tests/                              # Automated pytest suite
├── SUBMISSION_CHECKLIST.md             # Week 4 5-item submission & rehearsal tracker
├── Dockerfile                          # Containerized setup
└── requirements.txt                    # Python dependencies
```

---

## Team Ownership (Week 4)

| Member | Ownership |
| :--- | :--- |
| **Siddhinath** | `pipeline.py`, `sql/`, `src/civicpulse/measures.py`, `tests/` |
| **Manali** | `app.py`, `requirements.txt`, Streamlit Community Cloud deployment |
| **Harshini** | `report/findings.md`, `scripts/generate_report_metrics.py`, client KPI walkthrough |

---

<div align="center">

**CivicPulse Phase 1** · Vidarbha Urja Vitaran Limited · Live at [civicpulse-phase1.streamlit.app](https://civicpulse-phase1.streamlit.app/)

</div>
