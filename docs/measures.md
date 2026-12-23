# CivicPulse – KPI and Measure Definitions

## 1. Overview

This document defines the five canonical service analytics measures implemented in `src/civicpulse/measures.py`.

All measures use a shared filtering scope, including date range, complaint category, area classification, and subdivision.

## 2. Measure Definitions

### 2.1 Docket Volume (`volume`)

**Definition:** Total count of docket records within the selected reporting scope.

**Calculation:** `COUNT(*)` on the filtered docket facts.

**Filters:** Date range, category, area, and subdivision.

**Return type:** Integer.

### 2.2 Median Time to Close (`median_time_to_close_hours`)

**Definition:** Median resolution time in hours among closed dockets only.

**Calculation:** Continuous 50th percentile using `quantile_cont(resolution_hours, 0.50)`.

**Eligibility:** Only records with a non-null `closed_at` and `resolution_hours` are included.

**Return type:** Float, or `None` when no eligible closed dockets exist.

### 2.3 P90 Time to Close (`p90_time_to_close_hours`)

**Definition:** 90th-percentile resolution time in hours among closed dockets.

**Calculation:** Continuous 90th percentile using `quantile_cont(resolution_hours, 0.90)`.

**Eligibility:** Only records with a non-null `closed_at` and `resolution_hours` are included.

**Purpose:** Highlights the longer resolution times and tail delays.

**Return type:** Float, or `None` when no eligible closed dockets exist.

### 2.4 Open Backlog (`open_backlog`)

**Definition:** Count of unresolved docket records in the selected reporting scope.

**Calculation:** Counts records satisfying either of the following conditions:

- `closed_at IS NULL`
- Status is `OPEN` or `PENDING`.

**Filters:** Date range, category, area, and subdivision.

**Return type:** Integer.

### 2.5 SLA Compliance Share (`share_closed_within_allowed_time`)

**Definition:** Proportion of eligible closed dockets resolved within their applicable SLA target.

**Calculation:**

`Within-SLA eligible closed dockets / Total eligible closed dockets`

**SLA thresholds:**

- Urban no-supply complaints: 4 hours.
- Rural no-supply complaints: 24 hours.
- Other complaint categories: Targets are retrieved from `docs/VUVL_dockets_targets.csv` through the category dimension.

**Exclusions:**

- Planned shutdown dockets.
- Dockets with unclassified area types.
- Dockets without valid closure or resolution duration information.

**Return type:** Float between 0.0 and 1.0, or `None` when no eligible closed dockets exist.

**Note:** This measure returns a proportion, not a percentage. Multiply by 100 when displaying it as a percentage in reports or dashboards.

## 3. Common Filtering Scope

The five measures support the following shared filters:

- Start date and end date.
- Complaint category.
- Urban/rural area classification.
- Subdivision.

These filters ensure consistent comparisons across dashboard views and reports.

## 4. Implementation Reference

All five measures are centrally implemented in:

`src/civicpulse/measures.py`

The `get_all_measures()` function provides the canonical measure results using a shared filtering scope.

## 5. SLA Business Rules

- The SLA clock starts at `LOGGED_AT`.
- The clock operates 24 hours a day, 7 days a week.
- Urban and rural consumers have different default no-supply restoration standards.
- Planned maintenance shutdown dockets are excluded from SLA compliance calculations.

**Source:** `docs/project_spec.md` and `src/civicpulse/measures.py`