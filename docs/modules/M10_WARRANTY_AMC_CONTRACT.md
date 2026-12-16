# M10 Warranty / AMC / Contract

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** What coverage applies to this asset/service?
- **HPE CONFIRMED scope (section 7.2):** Coverage terms, provider, SLA, exclusions, expiry, renewal alerts, eligible claim validation.
- **Team owner / phase:** Naresh / Phase 7
- **Authoritatively owns:** Warranty, AMC, service contracts, provider, terms, exclusions, expiry, renewal, eligibility.
- **Consumes:** M02 assets.
- **Provides:** Coverage context to M05/M06/M11 and alerts.
- **Boundary rules:** Provides coverage; M11 owns SLA behaviour. `Asset.warranty_ref` is only a pointer today.
- **Status:** IMPLEMENTED (`apps.contracts`, D-049); automated tests in `tests/test_contracts_export.py`, `tests/test_warranty_download.py`, `tests/test_coverage_automation.py`, `tests/qa_playwright/test_phase2_api_contracts.py`, and `tests/unit_spec/test_part3_inv_war_sla_qr_anl.py`.
- **Where:** app `src/apps/contracts/`; API `/api/v1/coverage-agreements/` (aliases `/contracts/`, `/agreements/`, `/warranties/`), `/api/v1/contract-providers/` (`/providers/`), `/api/v1/coverage/` (live answer), `/api/v1/coverage-checks/` (persisted work-order decision); UI `/app/contracts/` (`/agreements/`, `/expiry/`, `/providers/`); asset page "Coverage" tab; work-order page coverage panel (HTMX fragments `/app/contracts/assets|work-orders/<id>/panel/`); permissions `contract.view|create|update|check`; Celery `fan_out_renewal_alerts` (12-hourly).


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `src/apps/contracts/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
