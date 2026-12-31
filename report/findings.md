# CivicPulse Phase 1 - Management Findings Report

**Client:** Vidarbha Urja Vitaran Limited (VUVL)  
**Project:** Service SLA Analytics  
**Reporting period:** 1 November 2025 - 31 October 2026  
**Database:** `data/warehouse/civicpulse.duckdb`  
**Status:** Draft - SLA classification and validation pending

## 1. Executive Summary

This report examines VUVL service docket volume and closure times during the reporting period.

The current warehouse contains 27,208 valid in-scope dockets. The median closure time is 12.9167 hours, and the 90th percentile (P90) closure time is 147.032 hours.

However, the current warehouse does not yet support a reliable urban-versus-rural SLA comparison. Subdivision classifications are currently set to MIXED, most category-specific SLA targets are missing, and planned-shutdown flags have not been populated using an approved schedule.

This report presents verified descriptive measures and identifies the outstanding requirements before final SLA conclusions can be made.

## 2. Dataset Overview

- Source: VUVL monthly docket CSV files.
- Reporting period: November 2025 to October 2026.
- Reporting date: Docket LOGGED_AT date.
- Warehouse fact table: `fact_dockets`.
- Docket volume: 27,208.

## 3. Key Service Performance Findings

### 3.1 Docket Volume

The current warehouse contains 27,208 valid in-scope docket records.

### 3.2 Median Closure Time

The median closure time is 12.9167 hours (approximately 12.92 hours).

Half of the closed dockets included in the calculation were resolved within approximately 12.92 hours.

### 3.3 90th Percentile Closure Time

The P90 closure time is 147.032 hours (approximately 147.03 hours).

Approximately 90% of the closed dockets included in the calculation were resolved within this duration.

These figures describe overall closure times; they do not establish SLA compliance.

## 4. Urban and Rural SLA Analysis

The primary client question asks whether rural consumers wait longer than the applicable restoration standard, which subdivisions are affected, and whether the gap with urban consumers is widening.

The current warehouse cannot reliably answer this question because:

1. All 21 records in `dim_subdivision` currently have the area type MIXED.
2. The supplied targets CSV contains six complaint categories, but only the three NO SUPPLY variations have populated SLA targets in `dim_category`.
3. The urban/rural mapping rules for mixed subdivisions and agricultural (AG) consumers are awaiting client clarification.
4. All current fact-table records are marked as not being planned shutdowns, rather than being matched against an approved shutdown schedule.

Therefore, urban-versus-rural SLA compliance, subdivision breach rankings, and changes in the urban-rural performance gap cannot yet be reported reliably.

## 5. Key Findings and Data Limitations

| Area | Finding |
|---|---|
| Docket volume | 27,208 |
| Median closure time | 12.9167 hours |
| P90 closure time | 147.032 hours |
| Subdivision classification | All 21 dimension records are MIXED |
| Category SLA targets | Only NO SUPPLY variations have populated targets |
| Planned shutdown | All current fact-table records are FALSE |
| Client clarifications | Urban/rural mapping and other rules remain pending |

The subdivision dimension also contains multiple name variants, such as DHARAMPETH and Dharampeth. These should be reviewed against the approved subdivision master before final subdivision-level reporting.

## 6. Recommendations

1. **Complete SLA target integration:** Load all approved category-specific restoration targets from the supplied targets CSV and validate category mappings.

2. **Confirm geographical classification:** Obtain the approved urban/rural mapping for mixed subdivisions and agricultural consumers before calculating comparative SLA performance.

3. **Complete planned-shutdown integration:** Obtain and integrate the approved shutdown schedule so affected dockets are correctly excluded from SLA compliance calculations.

## 7. Reproducible SQL Evidence

### 7.1 Docket Volume, Median and P90 Closure Time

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

### 7.2 Subdivision Area Classification

```sql
SELECT area_type, COUNT(*)
FROM dim_subdivision
GROUP BY area_type;
```

### 7.3 SLA Target Coverage

```sql
SELECT
    COUNT(*) AS total_dockets,
    COUNT(sla_target_hours) AS dockets_with_sla_target,
    COUNT(is_sla_breach) AS dockets_with_sla_result
FROM fact_dockets;
```

### 7.4 Planned Shutdown Flags

```sql
SELECT is_planned_shutdown, COUNT(*)
FROM fact_dockets
GROUP BY is_planned_shutdown;
```

## 8. Conclusion

The current warehouse provides a useful baseline for overall service volume and closure-time analysis.

However, the primary client question about rural restoration performance cannot yet be answered conclusively. Complete category targets, approved subdivision classifications, agricultural consumer rules, and planned-shutdown schedule integration are required before final SLA conclusions can be published.

This report should be updated after these outstanding data and business-rule requirements are resolved.