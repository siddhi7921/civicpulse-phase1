# CivicPulse Phase 1 — Pending Client Clarifications

The project specification identifies the following business rules and integration details as pending client confirmation. Please advise on each item so the corresponding configuration and implementation can be finalized.

## Business rules

1. **Batch-closure timestamps:** For batch-closed dockets, should restoration time be based on each docket's `CLOSED_AT` value or on a shift-end cutoff? Please specify the applicable rule and cutoff if the latter.
2. **Feeder events with blank feeder IDs:** The agreed 30-minute rolling-window grouping applies to dockets with a nonblank feeder. How should eligible no-supply dockets with a blank `FEEDER` be treated—left ungrouped, grouped using another key, or handled another way?
3. **Feeder-event restoration threshold:** What exact proportion of an event's dockets must be closed for the event to count as restored? The specification gives a configurable example of 80%, pending confirmation. Please also confirm how the restoration timestamp should be derived once the threshold is met.
4. **Urban/rural classification:** What mapping should determine the applicable urban or rural SLA for the three mixed subdivisions and for agricultural (`AG`) consumers? Please provide the approved classification rule or mapping table.
5. **August 2026 timestamp/schema anomaly:** What source-specific normalization rule should be applied to the `2026_08` file? Please confirm the expected timestamp/schema interpretation, including any timezone assumption if applicable.

## Planned-shutdown schedule integration

6. **Schedule input:** Planned-shutdown dockets must be flagged and excluded from the SLA compliance numerator and denominator. Please confirm the schedule file's expected format, delivery/location, required fields (including feeder and start/end timestamps), timezone, and whether a sample or authoritative file will be provided for Phase 1.

## Scope confirmations not defined in the specification

7. **Notifications:** Notifications and their delivery channels are not defined in the Phase 1 requirements. Are they out of scope, or should notifications be implemented? If required, please identify the triggering events and channels.
8. **Authentication and access control:** User authentication and role-based permissions are not defined. Is the dashboard intended to be restricted? If so, please specify the required roles and permissions.
9. **Operational error handling:** The specification requires ETL run logging and quarantine of invalid rows. Are additional retry/recovery behavior or user-facing error messages required for Phase 1?

## Already specified; no clarification requested

For records failing multiple checks, the design specifies one deterministic primary reason code per set-aside row, with non-PII diagnostic details retained separately where applicable. No further decision is needed unless the client wants to change that rule.

