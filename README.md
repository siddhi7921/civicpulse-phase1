# CivicPulse Phase 1: Data Foundation and Service Analytics

Week 1 foundation for service analytics built for **Vidarbha Urja Vitaran Limited**. This repository establishes a Python pipeline skeleton, data directory layout, readiness checks for the planned data and service-measure stages, and a minimal Streamlit dashboard placeholder. The current modules are stubs: they report readiness and do not yet ingest or analyze operational data.

## Repository structure

```text
.
├── data/
│   ├── raw/          # Source dockets; data files are ignored, .gitkeep is tracked
│   ├── staging/      # Intermediate Parquet data
│   └── warehouse/    # DuckDB warehouse artifacts
├── src/civicpulse/
│   ├── checks.py     # Pandera schema and row-check readiness
│   ├── dashboard.py  # Streamlit SLA analytics placeholder
│   ├── loader.py     # Raw docket -> Parquet staging readiness
│   ├── measures.py   # Feeder events and restoration SLA readiness
│   └── warehouse.py  # DuckDB warehouse readiness
├── tests/test_pipeline.py
├── pipeline.py       # One-command readiness pipeline
├── requirements.txt
└── Dockerfile
```

## Local setup (Python 3.11+)

From the repository root in Windows PowerShell:

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python --version
python -m pip install --upgrade pip
pip install -r requirements.txt
python pipeline.py
pytest
```

If the `py -3.11` launcher is unavailable and `python` is already Python 3.11 or newer, create the environment with `python -m venv .venv` instead. Confirm `python --version` reports 3.11 or higher before installing dependencies. If PowerShell blocks activation, follow your machine's execution-policy guidance or invoke `.venv\Scripts\python.exe` directly.

The pipeline prints each readiness step and returns exit code 0 on success. Its warehouse step imports DuckDB and ensures `data/warehouse` exists. The pytest suite checks the supported Python version and that the pipeline returns 0.

## Docker

Build and run the pipeline from the repository root:

```powershell
docker build -t civicpulse-phase1 .
docker run --rm civicpulse-phase1
```

## Git branching and pull request workflow

1. Start from the up-to-date `main` branch: `git switch main` and `git pull origin main`.
2. Create a focused feature branch, for example: `git switch -c feat/your-change`.
3. Make and test your changes with `python pipeline.py` and `pytest`.
4. Stage and commit the work: `git add .` and `git commit -m "feat: describe your change"`.
5. Push the branch: `git push -u origin feat/your-change`.
6. Open a pull request against `main`, describe the change and test results, and request review. Merge after required checks and approvals pass.



## **Team Role Allocation**

| Role               | Responsibilities                                                        | Assigned Member |
| ------------------ | ----------------------------------------------------------------------- | --------------- |
| Loader             | Raw monthly ingestion, PII stripping, Parquet staging                   | Siddhinath      |
| Checks             | Pandera schema validation, row-check reason codes                       | Manali          |
| Warehouse          | DuckDB fact, dimension, daily tables, idempotency                       | Siddhinath      |
| Measures           | Feeder-fault grouping, urban vs. rural SLA, median/p90, backlog metrics | Harshini        |
| Dashboard & Report | Live Streamlit app, management findings report                          | Piyush          |
