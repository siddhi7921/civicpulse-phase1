# CivicPulse Phase 1 - Management Findings Report

**Client:** Vidarbha Urja Vitaran Limited (VUVL)  
**Project:** Service SLA Analytics  
**Reporting period:** 1 November 2025 - 31 October 2026  
**Database:** `data/warehouse/civicpulse.duckdb`  
**Status:** Draft - SLA classification and validation pending

## 1. Executive Summary

The available warehouse data cannot yet confirm whether rural consumers are waiting longer than the applicable restoration standard, identify the affected subdivisions, or determine whether the rural-urban performance gap is widening.

This limitation is due to incomplete urban/rural classifications, missing category-specific SLA targets, and the absence of validated planned-shutdown exclusions.

The warehouse currently records 27,208 dockets, with a median closure time of 12.92 hours and a P90 closure time of 147.03 hours. These are overall service performance figures and must not be interpreted as evidence of rural or urban SLA compliance.

## 2. Client Reporting Formats

### 2.1 Weekly Docket Position (By Subdivision)

The weekly report must follow the client's required field order:

| Week ending | Circle | Subdivision | Brought forward | Logged | Closed | Pending | Beyond standard | Remarks (major feeder faults) |
|---|---|---|---|---|---|---|---|---|
| Pending validated weekly data | Pending | Pending | Pending | Pending | Pending | Pending | Pending | Pending |

Weekly figures will be populated after subdivision classifications and weekly docket data are validated.

### 2.2 Monthly Standards of Performance (By Complaint Nature)

The monthly report must follow the client's required field order:

| Month | Nature of complaint | Received | Within standard | Late | Pending | Percentage within standard |
|---|---|---|---|---|---|---|
| Pending validated monthly data | Pending | Pending | Pending | Pending | Pending | Pending |

Monthly figures will be populated after category-specific SLA targets and planned-shutdown exclusions are validated.

These tables represent the client's required reporting formats, not verified performance results. No figures have been invented.

## 3. Dataset Overview

- Source: VUVL monthly docket CSV files.
- Reporting period: November 2025 to October 2026.
- Reporting date: Docket LOGGED_AT date.
- Warehouse fact table: `fact_dockets`.
- Docket volume: 27,208.

## 4. Key Service Performance Findings

### 4.1 Docket Volume

The current warehouse contains 27,208 docket records.

### 4.2 Median Closure Time

The median closure time is 12.9167 hours (approximately 12.92 hours).

Half of the closed dockets included in the calculation were resolved within approximately 12.92 hours.

### 4.3 90th Percentile Closure Time

The P90 closure time is 147.032 hours (approximately 147.03 hours).

Approximately 90% of the closed dockets included in the calculation were resolved within this duration.

These figures describe overall closure times; they do not establish SLA compliance.

## 5. Urban and Rural SLA Analysis

The primary client question asks whether rural consumers wait longer than the applicable restoration standard, which subdivisions are affected, and whether the gap with urban consumers is widening.

The current warehouse cannot reliably answer this question because:

1. All 21 records in `dim_subdivision` currently have the area type MIXED.
2. The warehouse contains 14 complaint categories. Only three NO SUPPLY variations have both urban and rural SLA targets populated; the remaining 11 categories have missing targets.
3. All 27,208 fact-table records have NULL SLA target values and NULL SLA breach results. Therefore, actual SLA compliance cannot currently be calculated.
4. The urban/rural mapping rules for mixed subdivisions and agricultural (AG) consumers are awaiting client clarification.
5. All current fact-table records are marked as not being planned shutdowns, rather than being matched against an approved shutdown schedule.

Therefore, urban-versus-rural SLA compliance, subdivision breach rankings, and changes in the urban-rural performance gap cannot yet be reported reliably.

## 6. Key Findings and Data Limitations

| Area | Finding |
|---|---|
| Docket volume | 27,208 |
| Median closure time | 12.9167 hours |
| P90 closure time | 147.032 hours |
| Subdivision classification | All 21 dimension records are MIXED |
| Complaint categories | 14 total; 3 have both urban and rural targets; 11 are missing targets |
| Fact-table SLA targets | 0 of 27,208 dockets have populated targets |
| Fact-table SLA results | 0 of 27,208 dockets have populated breach results |
| Planned shutdown | All 27,208 fact-table records are FALSE |
| Client clarifications | Urban/rural mapping and other rules remain pending |

The subdivision dimension also contains multiple name variants, such as DHARAMPETH and Dharampeth. These should be reviewed against the approved subdivision master before final subdivision-level reporting.

## 7. Recommendations

1. **Complete SLA target integration:** Load all approved category-specific restoration targets from the supplied targets CSV and validate category mappings.

2. **Confirm geographical classification:** Obtain the approved urban/rural mapping for mixed subdivisions and agricultural consumers before calculating comparative SLA performance.

3. **Complete planned-shutdown integration:** Obtain and integrate the approved shutdown schedule so affected dockets are correctly excluded from SLA compliance calculations.

## 8. Reproducible SQL Evidence

### 8.1 Docket Volume, Median and P90 Closure Time

```sql
SELECT
    COUNT(*) AS docket_volume,
    QUANTILE_CONT(resolution_hours, 0.50)
        FILTER (
            WHERE closed_at IS NOT NULL
              AND resolution_hours IS NOT NULL
        ) AS median_close_time_hours,
    QUANTILE_CONT(resolution_hours, 0.90)
        FILTER (
            WHERE closed_at IS NOT NULL
              AND resolution_hours IS NOT NULL
        ) AS p90_close_time_hours
FROM fact_dockets
WHERE CAST(logged_at AS DATE)
    BETWEEN DATE '2025-11-01' AND DATE '2026-10-31';
```

### 8.2 Subdivision Area Classification

```sql
SELECT area_type, COUNT(*)
FROM dim_subdivision
GROUP BY area_type;
```

### 8.3 SLA Target Coverage

```sql
SELECT
    COUNT(*) AS total_dockets,
    COUNT(sla_target_hours) AS dockets_with_sla_target,
    COUNT(is_sla_breach) AS dockets_with_sla_result
FROM fact_dockets;
```

### 8.4 Category SLA Target Coverage

```sql
SELECT
    COUNT(*) AS total_categories,
    COUNT(*) FILTER (
        WHERE urban_sla_hours IS NOT NULL
          AND rural_sla_hours IS NOT NULL
    ) AS categories_with_both_targets,
    COUNT(*) FILTER (
        WHERE urban_sla_hours IS NULL
           OR rural_sla_hours IS NULL
    ) AS categories_missing_targets
FROM dim_category;
```

### 8.5 Planned Shutdown Flags

```sql
SELECT is_planned_shutdown, COUNT(*)
FROM fact_dockets
GROUP BY is_planned_shutdown;
```

## 9. Conclusion

The current warehouse provides a useful baseline for overall service volume and closure-time analysis.

However, the primary client question about rural restoration performance cannot yet be answered conclusively. Complete category targets, approved subdivision classifications, agricultural consumer rules, and planned-shutdown schedule integration are required before final SLA conclusions can be published.

This report should be updated after these outstanding data and business-rule requirements are resolved.