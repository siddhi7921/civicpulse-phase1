CivicPulse Phase 1 — Plain-Text Technical & Business Specification

Client: Vidarbha Urja Vitaran Limited (VUVL), Nagpur

Document Reference: Distilled from LogicVeda BRD LV/DEL/BRD/2026-122 (v1.0) & VUVL_report_formats.pdf

Release Target: v1.0.0 (Phase 1 — Data Foundation and Service Analytics)

1. Executive Context & Client Question

Vidarbha Urja Vitaran Limited distributes electricity to ~6.4 lakh consumers across 14 subdivisions in Nagpur city and surrounding rural areas.

Primary Client Question (Section 4): "Are rural consumers waiting longer for restoration than the standard allows, in which subdivisions, and is the gap with urban consumers widening?"

Core Domain Rules:

A feeder fault on an 11 kV line generates hundreds of individual consumer complaints; it must be measured both as one feeder event and as individual dockets.

Regulatory Standards of Performance (SoP) restoration limits differ for urban and rural consumers.

Dockets logged during a planned maintenance shutdown must be flagged and excluded from SLA breach performance metrics.

2. Technology Stack & Governance Constraints (Annexure A)

Language & Core Stack: Python 3.11+, Polars or pandas, pandera or Great Expectations, DuckDB over Parquet (data/staging/*.parquet -> data/warehouse/*.duckdb), Streamlit, pytest, Docker, and GitHub Actions. (No ML/forecasting libraries in Phase 1.)

Zero PII Outside Raw Files (Annexure A.3):

Raw monthly CSVs stay strictly in local data/raw/ (gitignored; never committed to GitHub).

CONSUMER_NAME and CONTACT must be dropped immediately upon ingestion before writing Parquet staging files, DuckDB tables, quarantine logs, test fixtures, or screenshots.

Reproducibility & Single Command (Annexure A.2):

Raw files are never edited by hand; every normalization rule lives in versioned Python/SQL code.

A single CLI command (python pipeline.py) must rebuild the entire warehouse and metrics from raw files on a clean machine.

Accounting & Idempotency Invariants:

For every monthly file processed: rows_read == rows_loaded + rows_set_aside.

Loading any monthly file twice must produce zero duplicates and leave previously generated monthly statements unchanged.

3. Input Dataset Schema & Observed Anomalies (Section 8 & Annexure B)

Archive: VUVL_dockets_Nov25_Oct26.zip (12 monthly CSVs from 2025_11 to 2026_10, totaling 36,518 rows, plus VUVL_dockets_targets.csv).

Expected Raw Columns:

DOCKET_NO (String): Complaint reference ID. Mostly unique; duplicates occur when the same complaint is logged via two channels (MODE).

LOGGED_AT (Timestamp string): Multiple date/time formats exist across files (e.g., DD-MM-YYYY HH:MM, DD/MM/YY HH:MM AM/PM, ISO-8601 YYYY-MM-DDTHH:MM:SS). One month (2026_08) exhibits a timestamp/schema anomaly requiring normalization.

CLOSED_AT (Timestamp string): Blank when docket is OPEN; some rows contain erroneous values earlier than LOGGED_AT.

NATURE (String): Complaint category with inconsistent casing/spacing (e.g., NO SUPPLY, No Supply, No Supply Area, VOLTAGE) and TEST rows.

SUBDIVISION (String): Administrative subdivision (~4% blank; mixed case, short/long names, and area suffixes like Hingna (R)).

STATUS (String): Docket state (OPEN, CLOSED, PENDING, mixed case).

MODE (String): Intake channel (Call Centre, Mobile App, Missed Call, Subdivision Office).

CONSUMER_NAME (String — PII): Drop immediately on ingest.

CONTACT (String — PII): Drop immediately on ingest.

FEEDER (String): 11 kV feeder code (blank on ~50% of no-supply dockets).

CONS_CAT (String): Consumer tariff category (RES, COM, IND, AG, occasionally blank).

Targets Lookup (docs/VUVL_dockets_targets.csv): Defines allowed restoration hours by standardized complaint NATURE and area classification (URBAN vs. RURAL).

4. Business Rules Agreed So Far (Section 5.2 & Section 11)

Reporting Month: A docket belongs to the calendar month in which it was logged (LOGGED_AT), regardless of when it closes.

24x7 SLA Clock: The restoration clock starts at LOGGED_AT and runs 24 hours a day, 7 days a week.

Default No-Supply Standards: 4 hours for urban consumers, 24 hours for rural consumers. Other complaint natures use thresholds from docs/VUVL_dockets_targets.csv.

Out-of-Scope Categories: Billing and new-connection dockets are identified by NATURE and excluded from all performance metrics (tracked in quarantine/exclusions so row counts reconcile).

Blank Subdivisions: Rows with blank SUBDIVISION are retained and mapped to "Unallocated", never dropped.

Test Rows: Rows where NATURE indicates TEST are excluded as non-dockets (recorded with reason code EXCL_TEST_RECORD).

Multi-Channel Duplicates: Identical DOCKET_NO logged across two MODE channels represents one docket; deduplicate deterministically (keeping earliest LOGGED_AT and latest CLOSED_AT, logging duplicate rows under EXCL_DUPLICATE_CHANNEL).

Reopened Dockets: A reopened docket retains its original LOGGED_AT timestamp.

Rounding Precision: Dashboard percentages display to 1 decimal place; the regulatory Monthly Statement displays percentages to 2 decimal places.

5. Functional Requirements by Pipeline Module

Module 1: loader (src/civicpulse/loader/)

R1–R3: Ingest one monthly CSV file at a time in any order (python pipeline.py --month YYYY_MM or full batch python pipeline.py).

Strip CONSUMER_NAME and CONTACT prior to writing Parquet staging files in data/staging/.

Normalize timestamp formats (LOGGED_AT, CLOSED_AT), standardize casing/whitespace on NATURE, SUBDIVISION, STATUS, and FEEDER, and compute SHA-256 file checksums to enforce idempotency (R2).

Write an entry to etl_run_log for every execution (run_id, source_file, file_checksum, rows_read, rows_loaded, rows_set_aside, duration_seconds, status, loaded_at).

Module 2: checks (src/civicpulse/checks/)

R4–R7: Validate every incoming row using pandera schemas and business rules.

Never silently drop or auto-correct invalid data; route failing or out-of-scope rows to rejects_dockets with a standardized reason_code:

ERR_MISSING_DOCKET_ID: DOCKET_NO is null or blank.

ERR_INVALID_TIMESTAMP: LOGGED_AT is null or unparseable.

ERR_CLOSED_BEFORE_LOGGED: CLOSED_AT is earlier than LOGGED_AT.

ERR_UNKNOWN_CATEGORY: NATURE cannot be mapped to a known complaint category.

ERR_UNKNOWN_SUBDIVISION: Non-blank SUBDIVISION does not match any of the 14 recognized VUVL subdivisions.

ERR_INVALID_STATUS: STATUS is outside allowed values (OPEN, CLOSED, PENDING).

EXCL_TEST_RECORD: NATURE is TEST.

EXCL_NON_SCOPE_CATEGORY: Billing or new-connection complaint excluded per Section 5.2.

EXCL_DUPLICATE_CHANNEL: Secondary row for an already-ingested DOCKET_NO.

Support generating a monthly Data Quality Note summarizing row counts by reason_code (R7).

Module 3: warehouse (src/civicpulse/warehouse/)

R8–R9: Build documented SQL tables in DuckDB (data/warehouse/civicpulse.duckdb) over clean Parquet staging:

raw_dockets_stage: Cleaned, PII-free staged dockets.

rejects_dockets: Quarantined/excluded rows with reason_code and non-PII payload.

etl_run_log: Per-file execution audit log.

dim_subdivision: 14 VUVL subdivisions + "Unallocated", with area_type (URBAN, RURAL, MIXED — parameterized via config pending client confirmation on mixed subdivisions).

dim_category: Standardized NATURE categories, is_in_scope, urban_sla_hours, rural_sla_hours.

dim_calendar: Date dimension (date_key, full_date, year, month, week_ending).

fact_dockets: Grain = 1 valid in-scope docket (docket_id, date_key, subdivision_key, category_key, feeder_id, outage_event_id, cons_cat, logged_at, closed_at, resolution_hours, sla_target_hours, is_within_sla, is_planned_shutdown, status).

fact_feeder_events: Grain = 1 grouped feeder outage event (outage_event_id, feeder_id, subdivision_key, event_start_at, event_restored_at, docket_count, event_duration_hours, sla_target_hours, is_within_sla, is_planned_shutdown).

daily_service_summary: Daily roll-up by date_key, subdivision_key, and category_key recording dockets_opened, dockets_closed, and open_backlog_eod.

Module 4: measures (src/civicpulse/measures/)

R10–R24: Define all KPIs once in a central module reused by both the dashboard and regulatory reports:

Volume: Dockets logged, closed, and open backlog by day, category, subdivision, and urban/rural class.

Time to Restore: Median (50th percentile) and 90th percentile (p90) restoration time in hours.

SLA Compliance Share: Percentage of closed in-scope dockets restored within allowed SLA hours (separately for urban and rural).

Open Backlog & Aging: Count and age distribution of unclosed dockets at period/day end.

Feeder-Fault Event Grouping (R15–R17): Group no-supply dockets sharing the same non-blank FEEDER within a 30-minute rolling window into one outage_event_id. Parameterize the event restoration quantile threshold (default configurable, e.g., 0.80 / 80% of event dockets closed) pending client confirmation on Open Point 3.

Planned Shutdown Exclusion (R20): Flag and exclude dockets matching client-supplied feeder shutdown windows from SLA compliance numerator and denominator.

Regulatory Layouts (VUVL_report_formats.pdf):

Weekly Docket Position (by Subdivision): Subdivision, Brought fwd, Logged, Closed, Pending, Beyond std., Remarks (listing major feeder faults).

Monthly Standards of Performance Statement (by Nature of Complaint): Nature of complaint, Received, Within std., Late, Pending, % within std. (2 decimal places, frozen per reporting month so loading later months never alters prior monthly statements per R23).

Module 5: dashboard (src/civicpulse/dashboard/) & Findings Report

R25–R28: Streamlit web application readable on a projector (<2s filter response):

Filters: Date range, Complaint Category (NATURE), Subdivision, Urban/Rural toggle, and Docket vs. Feeder-Event view toggle.

Visuals: Ranked subdivision SLA table, daily complaint trend, open backlog trend, urban vs. rural restoration gap comparison, and downloadable regulatory Weekly & Monthly tables.

R29–R30: Management Findings Report capped at at most 6 charts and 3 recommendations, directly answering the client's question with traceable DuckDB queries.

6. Pending Client Clarifications (Tracked in docs/brd_questions.md)

Configurable parameters in config/rules.yaml must keep these items easy to update once Prakash Deshmukh replies:

Batch-closure timestamp handling (CLOSED_AT vs. shift-end cutoff).

Grouping behavior for no-supply dockets with blank FEEDER.

Exact closure percentage defining when a feeder event is restored (R17 — "most" dockets closed).

Urban vs. rural mapping rules for the 3 mixed subdivisions and agricultural (AG) consumers.

Normalization rule for the August 2026 (2026_08) timestamp/schema anomaly.

Ingestion of the client's planned shutdown schedule file (R20).
