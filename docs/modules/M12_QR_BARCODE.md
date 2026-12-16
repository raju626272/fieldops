# M12 QR / Barcode Identification

Part of the ONE integrated FieldOps Nexus ERP. Read `docs/PROJECT_SOURCE_OF_TRUTH.md` and `docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md` first.

- **Answers:** How do we identify an asset physically and open it by scanning?
- **HPE CONFIRMED scope (section 7.2):** Generate/scan asset labels to open the asset profile or create a service event.
- **Team owner / phase:** Purva / Phase 8
- **Authoritatively owns:** Opaque identifiers, labels, scan resolution, authorization, approved service-event entry point.
- **Consumes:** M02 assets, M05.
- **Provides:** Asset context from a scan.
- **Boundary rules:** Identifiers opaque and non-secret, no sensitive DB ids. Does not own the incident/WO lifecycle.
- **Status:** IMPLEMENTED (`apps.identification`, D-050); verified across `tests/test_identification.py`, `tests/test_scan_to_incident.py`, and `tests/unit_spec/test_part3_inv_war_sla_qr_anl.py`.
- **Where:** app `src/apps/identification/`; API `/api/v1/asset-identifiers/`, `/api/v1/asset-identifiers/resolve/`; UI asset page "Labels" tab, `/app/scan/`, `/app/s/<token>/`, `/app/s/<token>/report/`, printable label, SVG/PNG downloads; permissions `qr.view|qr.generate` (+ `asset.view` / `incident.create` for scanning).


Related: `docs/REQUIREMENTS_TRACEABILITY_MATRIX.md`, `docs/DOMAIN_MODEL.md`, `docs/DECISIONS.md`, `src/apps/identification/README.md`.
Done means: requirement, feature, database, service, permission, tenant isolation, API/view, UI, browser workflow, PostgreSQL verification, audit verification, integration verification, automated + negative + regression tests (see PROJECT_SOURCE_OF_TRUTH section 5).
