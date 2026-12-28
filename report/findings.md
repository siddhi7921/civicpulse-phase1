# CivicPulse Phase 1 — Management Findings Report

**Client:** Vidarbha Urja Vitaran Limited (VUVL), Nagpur — Prakash Deshmukh  
**Primary Client Question:** *"Are rural consumers waiting longer for restoration than the standard allows, in which subdivisions, and is the gap with urban consumers widening?"*  
**Source of Truth for KPIs:** `src/civicpulse/measures.py` (re-exported via `measures.py`)  
**Documentation Sources:** `docs/project_spec.md`, `docs/design.md`, `docs/measures.md`, `docs/brd_questions.md`, `docs/pii_and_rebuild_check.md`

---

## 1. Executive Summary

- **Reporting Scope:** 12 monthly CSVs (`2025_11` to `2026_10`, ~36,518 raw rows) ingested into a PII-free DuckDB warehouse (`data/warehouse/civicpulse.duckdb`).
- **Zero-PII Compliance:** `CONSUMER_NAME` and `CONTACT` are stripped during ingestion before Parquet staging or DuckDB loading.
- **SLA Standards (`NO SUPPLY`):** **4.00 hours** for `URBAN` subdivisions and **24.00 hours** for `RURAL` subdivisions (`MIXED`/unclassified excluded from SLA share).
- **Planned Shutdown Exclusion:** Dockets flagged `is_planned_shutdown = TRUE` are excluded from both the numerator and denominator of SLA Share.

---

## 2. Canonical KPI Summary (Auto-Filled)

> Run `python scripts/generate_report_metrics.py` once the 12 monthly CSVs are loaded into `data/warehouse/civicpulse.duckdb` to replace the placeholders below.

<!-- METRICS_START -->
| Measure | Function (`measures.py`) | Overall | Urban | Rural | Notes |
| :--- | :--- | ---: | ---: | ---: | :--- |
| **Volume** | `get_volume()` | `[TBD]` | `[TBD]` | `[TBD]` | All in-scope logged dockets |
| **Median Close Time (hrs)** | `get_median_time_to_close()` | `[TBD]` | `[TBD]` | `[TBD]` | Closed dockets (`quantile_cont` 0.50) |
| **P90 Close Time (hrs)** | `get_p90_time_to_close()` | `[TBD]` | `[TBD]` | `[TBD]` | Closed dockets (`quantile_cont` 0.90) |
| **Open Backlog** | `get_open_backlog()` | `[TBD]` | `[TBD]` | `[TBD]` | `closed_at IS NULL` or `OPEN`/`PENDING` |
| **SLA Share (%)** | `get_share_closed_within_allowed_time()` | `[TBD]` | `[TBD]` | `[TBD]` | 4h Urban / 24h Rural NO SUPPLY; planned shutdowns excluded |
<!-- METRICS_END -->

---

## 3. Urban vs. Rural Gap & Subdivision Breakdown

| Subdivision | Area Type | Volume | Median Close (hrs) | P90 Close (hrs) | Open Backlog | SLA Share (%) |
| :--- | :--- | ---: | ---: | ---: | ---: | ---: |
| `[Auto-filled by generate_report_metrics.py]` | `[URBAN/RURAL/MIXED]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` | `[TBD]` |

---

## 4. Data Quality, Exclusions & Pending Client Clarifications

- **Out-of-Scope & Test Records:** Billing, new-connection, and `TEST` rows are quarantined in `rejects_dockets` with standardized reason codes (`EXCL_TEST_RECORD`, `EXCL_NON_SCOPE_CATEGORY`, `EXCL_DUPLICATE_CHANNEL`, etc.).
- **Accounting Invariant:** `rows_read == rows_loaded + rows_set_aside` for every monthly file.
- **Pending Confirmations (`docs/brd_questions.md`):**
  1. Batch-closure timestamp handling (`CLOSED_AT` vs. shift-end cutoff).
  2. Grouping behavior for no-supply dockets with blank `FEEDER`.
  3. Exact closure percentage defining when a feeder event is restored.
  4. Urban vs. rural classification for the 3 mixed subdivisions and agricultural (`AG`) consumers.
  5. Normalization rule for the August 2026 (`2026_08`) timestamp/schema anomaly.
  6. Ingestion of the client's planned shutdown schedule file.

---

## 5. Top 3 Recommendations (Draft)

1. **`[To be finalized after metrics load]`** — Prioritize restoration capacity and preventive maintenance in the lowest-performing rural subdivisions by P90 Close Time and SLA Share.
2. **`[To be finalized after metrics load]`** — Standardize `FEEDER` tagging and close-time recording at shift handoff to reduce unallocated/ambiguous outage events.
3. **`[To be finalized after metrics load]`** — Confirm classification rules for the 3 mixed subdivisions and ingest the official planned-shutdown schedule prior to Phase 2 reporting.
