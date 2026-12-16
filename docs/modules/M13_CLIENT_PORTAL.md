# M13 Client / Requester Portal

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** How do clients request service and follow up?
- **HPE CONFIRMED scope (section 7.2):** Raise service request, view status, attachments, scheduled visit, closure details.
- **Team owner / phase:** Purva / Phase 8
- **Authoritatively owns:** Client login, request creation, status, attachments, confirmation.
- **Consumes:** M05 workflow.
- **Provides:** Requests into M05.
- **Boundary rules:** Clients see only authorised records; no control of assignment, inventory, internal SLA configuration; closure follows the approved workflow.
- **Status:** IMPLEMENTED (`apps.portal`, D-051); verified across `tests/test_portal_auth.py`, `tests/test_portal_request_creation.py`, `tests/test_portal_request_tracking.py`, `tests/test_portal_closure_confirmation.py`, and `tests/test_portal_m13_remediation_regressions.py` (plus related `tests/test_portal_*.py` suites).
- **Where:** app `src/apps/portal/`; client UI `/app/portal/` (dashboard, requests, new, detail with visit + timeline + files + confirm/reopen); staff UI `/app/portal/accounts/`; API `/api/v1/portal/...` and `/api/v1/client/...` (`requests/`, `requests/{id}/status/`, `status/`, `assets/`, `me/`) (client-safe), `/api/v1/portal-accounts/` (staff); permissions `portal.request.create|view|confirm`, `portal.manage`.


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `src/apps/portal/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
