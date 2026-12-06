# CivicPulse Phase 1 — DuckDB Schema Design

This design translates `docs/project_spec.md` into a PII-free Parquet staging and DuckDB warehouse contract. The input file `docs/VUVL_dockets_targets.csv` was not present in the `main` tree when this design was prepared. Therefore, this document defines the target columns and lookup behavior but does not invent category-specific SLA values. Load those values from the approved targets file/config when available. The project specification's 4-hour urban and 24-hour rural no-supply standards are defaults only.

## Design conventions

- DuckDB SQL types are specified below. Identifiers are surrogate `BIGINT` keys unless noted; timestamps are normalized to `TIMESTAMP` (source timezone assumptions/configuration remain a client clarification).
- Raw monthly CSVs may contain source PII but remain local in ignored `data/raw/`. The word `raw` below means the **sanitized staging table**, not a copy of the source file.
- `CONSUMER_NAME` and `CONTACT` are prohibited from staging, quarantine/reject payloads, logs, dimensions, facts, extracts, and test fixtures. Drop them immediately after reading and before any persisted intermediate, diagnostic, or reject record.
- Primary keys are unique and not null. Foreign keys reference the named dimension/table key. DuckDB constraints should be declared where supported; enforce and test referential integrity in the build transaction as well.
- `month_key` uses `YYYYMM` as an integer and records the reporting month derived from `LOGGED_AT`.

## Tables

### `raw_dockets_stage` (`raw`)

Sanitized, normalized, validated, in-scope docket rows at one row per canonical docket after deterministic duplicate resolution. For identifiers from CSV, retain as strings; do not assume numeric docket IDs.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `docket_id` | `VARCHAR` | No | **PK**; canonical `DOCKET_NO` |
| `logged_at` | `TIMESTAMP` | No | Normalized `LOGGED_AT`; source of reporting month |
| `closed_at` | `TIMESTAMP` | Yes | Normalized `CLOSED_AT`; null for open/unclosed records |
| `nature` | `VARCHAR` | No | Standardized complaint nature/category |
| `subdivision` | `VARCHAR` | No | Standardized subdivision; blank source maps to `Unallocated` |
| `status` | `VARCHAR` | No | Standardized `OPEN`, `CLOSED`, or `PENDING` |
| `mode` | `VARCHAR` | Yes | Normalized intake channel retained to audit canonicalization |
| `feeder_id` | `VARCHAR` | Yes | Normalized feeder code; null if blank/unknown |
| `cons_cat` | `VARCHAR` | Yes | Normalized tariff category, e.g. RES/COM/IND/AG |
| `month_key` | `INTEGER` | No | `YYYYMM` derived from `logged_at` |
| `source_file` | `VARCHAR` | No | Input basename/month identifier; no PII |
| `source_row_number` | `BIGINT` | No | 1-based data-row position in the source file, for traceability |
| `file_checksum` | `VARCHAR` | No | SHA-256 hex checksum of source file |

### `rejects_dockets` (`rejects`)

One row per set-aside source row or disposition, including invalid, excluded, and secondary duplicate-channel rows. Payload is explicitly allow-listed and PII-free; do not serialize the original source row wholesale.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `reject_id` | `UUID` | No | **PK**; generated deterministic UUID from source checksum, row number, and disposition |
| `source_file` | `VARCHAR` | No | Source basename/month identifier |
| `source_row_number` | `BIGINT` | No | 1-based source data-row position |
| `file_checksum` | `VARCHAR` | No | SHA-256 checksum matching the run |
| `docket_id` | `VARCHAR` | Yes | Non-PII source docket reference when available; null if missing |
| `logged_at` | `TIMESTAMP` | Yes | Parsed timestamp when available |
| `nature` | `VARCHAR` | Yes | Normalized nature when available |
| `subdivision` | `VARCHAR` | Yes | Normalized subdivision when available |
| `status` | `VARCHAR` | Yes | Normalized status when available |
| `mode` | `VARCHAR` | Yes | Normalized intake channel when available |
| `feeder_id` | `VARCHAR` | Yes | Normalized feeder when available |
| `reason_code` | `VARCHAR` | No | One standardized reason code from the section below |
| `reason_detail` | `VARCHAR` | Yes | Short, non-PII diagnostic; never include source row dumps |
| `set_aside_at` | `TIMESTAMP` | No | Processing timestamp |

**Keys:** PK `reject_id`. No FK: rejects may have invalid or unresolved dimension references. A set-aside row may have more than one failed check; record one deterministic primary reason per row for mutually exclusive accounting, with any additional diagnostics kept in non-PII `reason_detail` or a separately designed child table.

### `etl_run_log` (`run_log`)

One audit row per monthly-file execution attempt, including idempotent no-op reruns and failures. Do not store raw row contents or PII.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `run_id` | `UUID` | No | **PK**; unique execution identifier |
| `source_file` | `VARCHAR` | No | Source basename/month identifier |
| `month_key` | `INTEGER` | Yes | `YYYYMM` if inferable |
| `file_checksum` | `VARCHAR` | No | SHA-256 of exact input bytes |
| `rows_read` | `BIGINT` | No | Number of data rows read (header excluded) |
| `rows_loaded` | `BIGINT` | No | Number of canonical rows written to staging for this execution |
| `rows_set_aside` | `BIGINT` | No | Number of source rows rejected, excluded, or deduplicated as secondary rows |
| `duration_seconds` | `DOUBLE` | No | Non-negative elapsed processing time |
| `status` | `VARCHAR` | No | `SUCCESS`, `NO_OP`, or `FAILED` |
| `loaded_at` | `TIMESTAMP` | No | Execution time |
| `error_summary` | `VARCHAR` | Yes | Sanitized, non-PII failure summary |

**Keys:** PK `run_id`. `file_checksum` and `month_key` are indexed lookup/idempotency attributes, not unique keys: repeated attempts must be auditable.

### `dim_subdivision` (`dimension`)

One row per recognized VUVL subdivision plus `Unallocated`.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `subdivision_key` | `BIGINT` | No | **PK**; warehouse surrogate key |
| `subdivision_name` | `VARCHAR` | No | Canonical name; unique, including `Unallocated` |
| `area_type` | `VARCHAR` | No | `URBAN`, `RURAL`, or `MIXED`; mixed mapping configurable pending client confirmation |
| `is_allocated` | `BOOLEAN` | No | False only for `Unallocated` |
| `valid_from` | `DATE` | No | Effective start date for type/name mapping |
| `valid_to` | `DATE` | Yes | Exclusive end date; null means current |

**Keys:** PK `subdivision_key`; unique (`subdivision_name`, `valid_from`).

### `dim_category` (`dimension`)

One row per standardized complaint nature, with approved scope and target values. Seed from the approved targets lookup and agreed out-of-scope categories.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `category_key` | `BIGINT` | No | **PK**; warehouse surrogate key |
| `nature` | `VARCHAR` | No | Canonical standardized nature; unique |
| `is_in_scope` | `BOOLEAN` | No | Whether the category contributes to service performance metrics |
| `urban_sla_hours` | `DECIMAL(8,2)` | Yes | Approved urban restoration target; nullable only where not applicable/unconfirmed |
| `rural_sla_hours` | `DECIMAL(8,2)` | Yes | Approved rural restoration target; nullable only where not applicable/unconfirmed |
| `target_source` | `VARCHAR` | Yes | Approved lookup/config provenance |
| `valid_from` | `DATE` | No | Target effective start date |
| `valid_to` | `DATE` | Yes | Exclusive end date; null means current |

**Keys:** PK `category_key`; unique (`nature`, `valid_from`). The target CSV was absent on `main` at design time, so do not mark any missing target as an inferred value; no-supply defaults (urban 4, rural 24) must be identified as defaults and superseded by approved configured targets if applicable.

### `dim_calendar` (`dimension`)

One row per calendar date.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `date_key` | `INTEGER` | No | **PK**; `YYYYMMDD` |
| `full_date` | `DATE` | No | Calendar date; unique |
| `year` | `SMALLINT` | No | Calendar year |
| `month` | `SMALLINT` | No | Calendar month, 1–12 |
| `week_ending` | `DATE` | No | Configured week-ending date used by weekly reports |

**Keys:** PK `date_key`; unique `full_date`.

### `fact_dockets` (`fact`)

Grain: one canonical, valid, in-scope docket. A fact row is excluded from SLA numerator/denominator when it is marked as a planned-shutdown docket; it may still be reported in volume according to the agreed metric definitions.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `docket_id` | `VARCHAR` | No | **PK**; degenerate docket identifier, unique at this grain |
| `date_key` | `INTEGER` | No | **FK** → `dim_calendar.date_key`; logged date |
| `subdivision_key` | `BIGINT` | No | **FK** → `dim_subdivision.subdivision_key` |
| `category_key` | `BIGINT` | No | **FK** → `dim_category.category_key` |
| `feeder_id` | `VARCHAR` | Yes | Source feeder code; blank/unknown is null |
| `outage_event_id` | `UUID` | Yes | **FK** → `fact_feeder_events.outage_event_id`; null when not a grouped no-supply event |
| `cons_cat` | `VARCHAR` | Yes | Standardized tariff category; non-PII |
| `logged_at` | `TIMESTAMP` | No | Original normalized docket-log time |
| `closed_at` | `TIMESTAMP` | Yes | Normalized closure time; null if still open |
| `resolution_hours` | `DECIMAL(12,4)` | Yes | 24x7 elapsed hours; null while unclosed |
| `sla_target_hours` | `DECIMAL(8,2)` | Yes | Target selected by category and area type for this docket |
| `is_sla_breach` | `BOOLEAN` | Yes | Null when not closed or no target; otherwise resolution exceeds target |
| `is_planned_shutdown` | `BOOLEAN` | No | True when matching configured shutdown window |
| `source_file` | `VARCHAR` | No | Provenance basename/month identifier |
| `source_row_number` | `BIGINT` | No | Canonical source-row position |
| `file_checksum` | `VARCHAR` | No | Source checksum for lineage/idempotency |

**Keys:** PK `docket_id`; FKs as above. Enforce unique canonical docket ID across the loaded reporting history after duplicate resolution.

### `fact_feeder_events` (`fact`)

Grain: one grouped feeder outage event. Group eligible no-supply dockets for the same nonblank feeder using the configured 30-minute rolling-window rule; blank-feeder handling and restoration closure threshold remain configurable pending client clarification.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `outage_event_id` | `UUID` | No | **PK**; deterministic event identifier derived from grouping inputs/rule version |
| `date_key` | `INTEGER` | No | **FK** → `dim_calendar.date_key`; event start date |
| `subdivision_key` | `BIGINT` | No | **FK** → `dim_subdivision.subdivision_key` |
| `feeder_id` | `VARCHAR` | No | Nonblank normalized feeder code |
| `event_start_at` | `TIMESTAMP` | No | Earliest member docket log time |
| `event_restored_at` | `TIMESTAMP` | Yes | Configured restoration time; null while event remains open |
| `docket_count` | `BIGINT` | No | Number of canonical member dockets; positive |
| `event_duration_hours` | `DECIMAL(12,4)` | Yes | 24x7 elapsed event duration; null if unrestored |
| `sla_target_hours` | `DECIMAL(8,2)` | Yes | Applicable target for the event metric |
| `is_sla_breach` | `BOOLEAN` | Yes | Null if event is unrestored or target unavailable |
| `is_planned_shutdown` | `BOOLEAN` | No | True if event overlaps an applicable planned shutdown |
| `grouping_rule_version` | `VARCHAR` | No | Version/config identifier for reproducibility |

**Keys:** PK `outage_event_id`; FKs `date_key`, `subdivision_key`. `fact_dockets.outage_event_id` references this key. Event membership is represented by that FK on docket facts.

### `daily_service_summary` (`daily`)

Grain: one row per date, subdivision, and category. Store additive counts; compute ratios and percentiles from facts rather than averaging precomputed daily percentages.

| Column | DuckDB type | Null? | Key / meaning |
|---|---|---:|---|
| `date_key` | `INTEGER` | No | **PK part, FK** → `dim_calendar.date_key` |
| `subdivision_key` | `BIGINT` | No | **PK part, FK** → `dim_subdivision.subdivision_key` |
| `category_key` | `BIGINT` | No | **PK part, FK** → `dim_category.category_key` |
| `dockets_opened` | `BIGINT` | No | Count logged on this date |
| `dockets_closed` | `BIGINT` | No | Count closed on this date |
| `open_backlog_eod` | `BIGINT` | No | Open in-scope docket count at end of day |
| `built_at` | `TIMESTAMP` | No | Warehouse build timestamp |

**Keys:** Composite PK (`date_key`, `subdivision_key`, `category_key`); FKs to all three dimensions.

## Accounting, PII, and reload guarantees

### PII boundary

The only permitted PII location is the ignored local source CSV under `data/raw/`. Ingestion first reads the file into a transient in-memory frame, drops `CONSUMER_NAME` and `CONTACT` immediately, and only then normalizes, validates, logs, stages, or quarantines rows. Schema allow-lists for `raw_dockets_stage`, `rejects_dockets`, and every warehouse table contain no PII fields. Never include full input rows, PII values, or PII-bearing exception text in logs, rejects, snapshots, fixtures, or screenshots. Add schema tests that fail if either forbidden column is present in any persisted schema.

### Row accounting invariant

For each input execution, define `rows_read` as the number of source data records excluding the header. Each source row receives exactly one primary disposition:

1. `rows_loaded`: one canonical valid, in-scope row written to `raw_dockets_stage` (and eligible for facts); or
2. `rows_set_aside`: one row written to `rejects_dockets`, including validation failures, out-of-scope/test rows, and secondary channel duplicates.

Before marking a run successful, assert `rows_read = rows_loaded + rows_set_aside`. Use deterministic validation precedence when several checks fail so a row is counted once. A failed assertion aborts/rolls back the monthly transaction and records a failed run with sanitized diagnostics; do not silently discard a row. A checksum-identical already-processed file is a `NO_OP` rerun: report its original source-row accounting for that input attempt while making zero data mutations and creating no duplicate rows.

### Idempotent monthly reload

Calculate SHA-256 from the exact monthly file bytes and use `(month_key, file_checksum)` to detect a byte-identical input rerun. Keep every attempt in `etl_run_log`, but do not append duplicate stage/fact/daily rows on a matching successful checksum. For a changed file for an existing month, rebuild that month's derived rows deterministically in a transaction: stage new sanitized rows, validate accounting and keys/FKs, replace only that month’s staging/reject/fact outputs, then refresh affected daily aggregates. Commit only after all checks pass; otherwise roll back so previously generated monthly statements and warehouse outputs remain unchanged. Deterministic duplicate selection (earliest `logged_at`, latest non-null `closed_at`, stable tie-break by source row) and deterministic event IDs ensure repeated builds yield the same outputs. Freeze published monthly statements by reporting month/version so reprocessing cannot mutate a previously frozen statement without an explicit restatement action.

## Row-Check Reason Codes

Use one primary reason per set-aside row, applying the validation order below so accounting is mutually exclusive. Preserve the source row number and non-PII details for audit. The codes and rules below are the codes specified in `docs/project_spec.md`.

| Reason code | Rule / one-line description |
|---|---|
| `ERR_MISSING_DOCKET_ID` | `DOCKET_NO` is null, empty, or whitespace after trimming. |
| `ERR_INVALID_TIMESTAMP` | `LOGGED_AT` is null or cannot be parsed using the configured accepted timestamp formats. |
| `ERR_CLOSED_BEFORE_LOGGED` | A parsed `CLOSED_AT` is earlier than the parsed `LOGGED_AT`. |
| `ERR_UNKNOWN_CATEGORY` | Normalized `NATURE` cannot be mapped to a known standardized complaint category. |
| `ERR_UNKNOWN_SUBDIVISION` | Nonblank normalized `SUBDIVISION` does not match a recognized VUVL subdivision; blank values instead map to `Unallocated`. |
| `ERR_INVALID_STATUS` | Normalized `STATUS` is not one of `OPEN`, `CLOSED`, or `PENDING`. |
| `EXCL_TEST_RECORD` | `NATURE` identifies a test record, which is not a consumer docket. |
| `EXCL_NON_SCOPE_CATEGORY` | Billing or new-connection category is out of performance-metric scope and set aside from the in-scope dataset. |
| `EXCL_DUPLICATE_CHANNEL` | Secondary occurrence of a canonical `DOCKET_NO` across intake channels is set aside after deterministic deduplication. |
