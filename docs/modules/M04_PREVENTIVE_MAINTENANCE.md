# M04 Preventive Maintenance

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** How do we maintain equipment before it fails?
- **HPE CONFIRMED scope (section 7.2):** Time/meter-based schedules, recurring job generation, checklists, maintenance windows, reminders.
- **Team owner / phase:** Prasad / Sub-TL / Phase 5
- **Authoritatively owns:** PM plans, schedules, windows, reminders; the PM lifecycle SCHEDULED -> DUE -> GENERATED -> ASSIGNED -> COMPLETED -> VERIFIED -> NEXT CYCLE.
- **Consumes:** M02 assets/meters, M03, M08 checklists, M01 calendars.
- **Provides:** Maintenance demand: generated Work Orders (owned by M06).
- **Boundary rules:** Creates demand only; M06 owns the WO. Scheduler idempotent, no duplicates, handles missed/overdue cycles, concurrency-safe.
- **Status:** IMPLEMENTED (Phase 5; app `maintenance`, D-043; verified in `tests/test_m04_*.py` and `tests/test_celery_schedule.py`). Missed-cycle policy (one catch-up order) confirmed by the Team Lead: D-045. Exposed APIs include `/api/v1/maintenance-plans/`, `/api/v1/maintenance-plans/generate-work-orders/`, `/api/v1/maintenance-plans/{id}/generate-work-orders/`, `/api/v1/maintenance-schedules/`, and `/api/v1/maintenance-cycles/`.


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `docs/PHASE_5_ACCEPTANCE_REPORT.md`, `src/apps/maintenance/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
