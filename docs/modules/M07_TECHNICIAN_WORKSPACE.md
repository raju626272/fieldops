# M07 Technician Workspace

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** How does the technician execute assigned work?
- **HPE CONFIRMED scope (section 7.2):** Assigned jobs, route/site details, checklist, notes, attachments, parts usage, time entry, completion evidence.
- **Team owner / phase:** Prasad / Sub-TL / Phase 3
- **Authoritatively owns:** Technician-facing experience only: My Jobs, job detail, start/hold/resume/complete actions that call M06.
- **Consumes:** M06 (authoritative WO), M08, M09, M01, M02.
- **Provides:** Execution evidence into M06/M08/M09.
- **Boundary rules:** Must not become a second Work Order lifecycle.
- **Status:** IMPLEMENTED (`apps.workspace`, D-041); verified across `tests/test_workspace_*.py`, `src/apps/workspace/tests.py`, and Playwright QA suites.


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/END_TO_END_TECHNICIAN_WORKSPACE_EXECUTION_WORKFLOW.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `src/apps/workspace/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
