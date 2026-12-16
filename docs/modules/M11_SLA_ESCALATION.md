# M11 SLA & Escalation

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** What timing applies, and was it breached?
- **HPE CONFIRMED scope (section 7.2):** Response/resolution targets by priority, automated escalation, breach tracking, supervisor alerts.
- **Team owner / phase:** Team Lead / Phase 6
- **Authoritatively owns:** SLA profiles, priority mapping, timers, pause rules, breaches, escalation rules and events.
- **Consumes:** Incident / Breakdown, Work Order, and contract/AMC coverage data.
- **Provides:** Breach/escalation data to M14, M15 and notifications.
- **Boundary rules:** Response and resolution are separate. Targets default to 24/7 elapsed minutes (D-047) with optional operating-calendar awareness (`use_business_hours`, `src/apps/sla/calendar.py`). Pause states are configurable per policy. Celery Beat runs `fan_out_sla_monitor` (`60 s` default, `180 s` default on Render via `CELERY_SLA_MONITOR_SECONDS`), dispatching only active organizations with open/at-risk/breached trackings and deduplicating notifications/escalations.
- **Policy selection:** Client, contract/AMC, asset, asset category, site, service type, then organization default. Contract-linked policies are considered only for active agreements that cover the asset and are in force; exclusions apply. If a higher-priority policy has no target for the subject priority, selection continues to the next applicable policy. The chosen policy and selection reason are persisted on the tracking record.
- **Lifecycle:** Running, At Risk, Paused, Breached, Under Review, Closed, and Cancelled are persisted tracking states. Resolution enters Supervisor Review; a later confirmation/closure closes the SLA record. A linked Work Order uses the originating request's tracking and does not create a second clock.
- **Status:** Implemented in `src/apps/sla/`; verified across `src/apps/sla/tests.py`, `tests/test_sla_business_hours.py`, `tests/test_sla_hold_pause.py`, `tests/test_sla_prd_closure.py`, and `tests/test_celery_schedule.py`.


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `src/apps/sla/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
