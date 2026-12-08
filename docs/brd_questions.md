# CivicPulse Phase 1 — Pending Client Clarifications

After reviewing the CivicPulse Phase 1 Business Requirements Document, including its acceptance criteria and supporting design notes, several points require clarification before implementation.

## 1. Notifications

- Are notifications required in Phase 1?
- If yes, which events should trigger notifications, and through which channels?

## 2. User Roles and Permissions

- Does the application require user authentication or role-based access control?
- If yes, what roles and permissions should be supported?

## 3. Data Validation

- When a record fails multiple validation checks, should the system assign one primary rejection reason while retaining additional diagnostic information?

## 4. Error Handling

- Are additional retry, recovery, or user-facing error-handling mechanisms expected beyond the ETL audit logging and quarantine processes already specified?

## 5. Outstanding Business Rules

- What threshold should determine feeder-event restoration?
- How should dockets with blank feeder IDs be handled?
- What mapping rule should apply to mixed urban/rural areas and agricultural consumers?
- How should the August 2026 timestamp/schema anomaly be treated?
- Should planned-shutdown schedules be included in Phase 1 data ingestion?

Please confirm these items when available. The clarifications will help ensure the implementation meets the intended business requirements and acceptance criteria.
