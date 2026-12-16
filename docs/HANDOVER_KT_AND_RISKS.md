# FieldOps Nexus — Handover, Knowledge Transfer & Risks Register

Technical handover and Knowledge Transfer (KT) package summarizing architecture, module documentation across all 21 Django apps, QA/CI gates, security controls, and open operational risks.

---

## 1. System & Architecture Walkthrough

- **Platform:** Multi-tenant Enterprise Asset Management, Preventive Maintenance & Field Service ERP built on **Python 3.12**, **Django 5.2**, **Django REST Framework**, **drf-spectacular** (OpenAPI 3 schema), **PostgreSQL 17** (`fieldops` schema), **Redis 7**, **Celery 5**, and **Bootstrap + HTMX** server-rendered templates (with `reportlab`, `openpyxl`, `segno`, and `python-barcode` for reports and asset labels).
- **Entry & Reference Guides:**
  - [Project Root README](../README.md) — Quickstart, demo credentials, API/test summary.
  - [Architecture Overview](ARCHITECTURE.md) — Request pipeline, tenant isolation (`TenantContextMiddleware`, `TenantAPIMixin`, `TenantManager`), HTML vs API layers, platform console boundaries.
  - [Domain Model](DOMAIN_MODEL.md) — Multi-tenant data model, migrations, immutability guarantees, and constraints.
  - [RBAC Permission Matrix](RBAC_MATRIX.md) — Complete 12 system roles × 99 permissions matrix and implication rules.
  - [Operations & Admin Guide](OPERATIONS_ADMIN_GUIDE.md) — Onboarding, `fieldops_migrator`/`fieldops_app` role split, backups, Celery Beat intervals, Redis/Axes/Brevo/S3 ops, and troubleshooting.
  - [Deployment & Environments](DEPLOYMENT.md) — Docker Compose, Render Free topology, Supabase S3, and DB hardening steps.
  - [Project Source of Truth](PROJECT_SOURCE_OF_TRUTH.md), [Decisions Log](DECISIONS.md), and [Requirements Traceability Matrix](REQUIREMENTS_TRACEABILITY_MATRIX.md).

---

## 2. Complete 21-Module Index & Codebase Map

Every Django app inside `src/apps/` provides a dedicated module `README.md` detailing its models, permissions, service functions, Celery tasks, management commands, UI/API routes, and test coverage.

### 2.1 Platform, Security & Presentation Foundation (`7` apps)

| App | Module Guide | Core Responsibility |
|---|---|---|
| `core` | [`src/apps/core/README.md`](../src/apps/core/README.md) | `TenantOwnedModel`, `TenantManager`, `StateMachine`, `RequestIdMiddleware`, `IntegrationEvent` transactional outbox, Brevo email backend |
| `accounts` | [`src/apps/accounts/README.md`](../src/apps/accounts/README.md) | Custom `User`, session + JWT auth, bounded-concurrency Argon2id hasher, `django-axes` integration, invitation activation |
| `tenancy` | [`src/apps/tenancy/README.md`](../src/apps/tenancy/README.md) | `Organization`, `Membership`, active tenant resolution middleware & DRF mixin, org scheduling/deletion |
| `rbac` | [`src/apps/rbac/README.md`](../src/apps/rbac/README.md) | 99-code permission catalog, 12 system role templates, short-TTL Redis permission cache & mutation invalidation |
| `files` | [`src/apps/files/README.md`](../src/apps/files/README.md) | Centralized `Attachment` storage (local or private Supabase S3) and per-target RBAC download guards |
| `notifications` | [`src/apps/notifications/README.md`](../src/apps/notifications/README.md) | In-app notifications, email dispatch wrapper, header polling badge |
| `ui` | [`src/apps/ui/README.md`](../src/apps/ui/README.md) | `shell.html` layout, role-filtered navigation registry, HTMX search/switchers, public marketing & legal pages |

### 2.2 Functional ERP Domain Modules (`14` apps + `M01`–`M15` Specs)

| Module ID | App(s) | App Code Guide | Functional Spec |
|---|---|---|---|
| **M01** | `sites` | [`src/apps/sites/README.md`](../src/apps/sites/README.md) | [M01 Site & Location](modules/M01_SITE_LOCATION.md) |
| **M02 / M03** | `assets` | [`src/apps/assets/README.md`](../src/apps/assets/README.md) | [M02 Asset Registry](modules/M02_ASSET_REGISTRY.md), [M03 Asset Hierarchy](modules/M03_ASSET_HIERARCHY.md) |
| **M04** | `maintenance` | [`src/apps/maintenance/README.md`](../src/apps/maintenance/README.md) | [M04 Preventive Maintenance](modules/M04_PREVENTIVE_MAINTENANCE.md) |
| **M05** | `incidents` | [`src/apps/incidents/README.md`](../src/apps/incidents/README.md) | [M05 Incident & Service Request](modules/M05_INCIDENT_BREAKDOWN.md) |
| **M06** | `workorders` | [`src/apps/workorders/README.md`](../src/apps/workorders/README.md) | [M06 Work Order Management](modules/M06_WORK_ORDER.md) |
| **M07** | `workspace` | [`src/apps/workspace/README.md`](../src/apps/workspace/README.md) | [M07 Technician Workspace](modules/M07_TECHNICIAN_WORKSPACE.md) |
| **M08** | `checklists` | [`src/apps/checklists/README.md`](../src/apps/checklists/README.md) | [M08 Inspection & Checklists](modules/M08_INSPECTION_CHECKLIST.md) |
| **M09** | `inventory` | [`src/apps/inventory/README.md`](../src/apps/inventory/README.md) | [M09 Spare Parts & Inventory](modules/M09_INVENTORY.md) |
| **M10** | `contracts` | [`src/apps/contracts/README.md`](../src/apps/contracts/README.md) | [M10 Warranty, AMC & Contracts](modules/M10_WARRANTY_AMC_CONTRACT.md) |
| **M11** | `sla` | [`src/apps/sla/README.md`](../src/apps/sla/README.md) | [M11 SLA & Escalation](modules/M11_SLA_ESCALATION.md) |
| **M12** | `identification` | [`src/apps/identification/README.md`](../src/apps/identification/README.md) | [M12 QR & Barcode](modules/M12_QR_BARCODE.md) |
| **M13** | `portal` | [`src/apps/portal/README.md`](../src/apps/portal/README.md) | [M13 Client Portal](modules/M13_CLIENT_PORTAL.md) |
| **M14** | `dashboards` | [`src/apps/dashboards/README.md`](../src/apps/dashboards/README.md) | [M14 Dashboards & Analytics](modules/M14_DASHBOARDS.md) |
| **M15** | `audit` | [`src/apps/audit/README.md`](../src/apps/audit/README.md) | [M15 Audit & Compliance](modules/M15_AUDIT.md) |

---

## 3. Quality, CI & Verification Gates

- **Automated CI Workflows (`.github/workflows/`):**
  - [`ci.yml`](../.github/workflows/ci.yml) — Lint (`ruff`), migration drift (`makemigrations --check --dry-run`), `manage.py check --deploy`, OpenAPI validation, test suite, `pip-audit`, `gitleaks`, and Docker build checks.
  - [`tests.yml`](../.github/workflows/tests.yml) — Full pytest test execution against PostgreSQL.
  - [`keepalive.yml`](../.github/workflows/keepalive.yml) — Scheduled `/health/live/` probe for Render staging.
- **Test Suites:** Unit, API, RBAC/tenant-isolation, query-budget, and regression tests reside under `tests/` and `src/apps/{assets,sla,workspace}/tests.py`, plus browser E2E suites in `tests/qa_playwright/` (`run_multi_browser.py` supports Chrome/Edge/Firefox). Latest verified baselines are tracked in the [Project Root README](../README.md).
- **Pre-Release Verification Checklist:**
  - `python manage.py makemigrations --check --dry-run` returns zero drift.
  - `DJANGO_SETTINGS_MODULE=config.settings.prod python manage.py check --deploy --fail-level ERROR` exits cleanly.
  - `python manage.py spectacular --validate --file NUL` reports zero OpenAPI schema errors.
  - `ruff check src tests manage.py` passes with zero errors.
  - Security checks (`pip-audit`, `bandit`, `gitleaks`) show zero unresolved Critical/High issues.

---

## 4. Security Controls Verification Summary

| Control Domain | Implementation | Evidence / Code Reference |
|---|---|---|
| Tenant data isolation | Default `TenantManager` fails closed without active `tenant_context` | `src/apps/core/tenant.py`, `src/apps/tenancy/middleware.py`, `src/apps/tenancy/api.py` |
| Role & site authorization | 99 registered permissions (`90` site-scoped, `9` org-wide) enforced server-side on HTML, DRF, and object layers | `src/apps/rbac/services.py`, `src/apps/ui/mixins.py`, `src/apps/core/apiutils.py`, [RBAC_MATRIX.md](RBAC_MATRIX.md) |
| Password hashing & brute force | Argon2id (`ARGON2_MAX_CONCURRENT` bounded semaphore) + `django-axes` Redis `AxesCacheHandler` (fallback DB handler) | `src/apps/accounts/hashers.py`, `src/config/settings/base.py` |
| Audit log immutability | Append-only `AuditLog` protected by PostgreSQL trigger `audit_auditlog_immutable` + `fieldops_app` role split | `src/apps/audit/models.py`, [`scripts/harden_db_roles.py`](../scripts/harden_db_roles.py) |
| Private attachment delivery | Private Supabase S3 bucket (`fieldops-uploads`) + per-target authorization checks before file streaming | `src/apps/files/access.py`, `src/apps/files/views.py` |
| Safe exports & integrity | Formula-injection prefix neutralization in CSV/XLSX and SHA-256 checksum manifests in ZIP evidence packs | `src/apps/audit/exports.py`, `src/apps/audit/evidence.py`, `src/apps/contracts/exports.py` |

---

## 5. Known Operational Risks & Handover Actions

| Risk ID | Severity | Area | Description & Current Mitigation / Required Action |
|---|---|---|---|
| `KT-R01` | **High** | Database Privilege Split | Confirm [`scripts/harden_db_roles.py`](../scripts/harden_db_roles.py) has been executed against production Supabase (`rnfguqxrrbrjtqhwjlbo`) so runtime role `fieldops_app` cannot execute `TRUNCATE` on `audit_auditlog`, and rotate the Supabase `postgres` admin password while deleting any unused paused `ap-south-1` project. |
| `KT-R02` | **Medium** | Hosting Tier Capacity | Live staging [`render.yaml`](../render.yaml) runs on Render Free (`0.1 vCPU`, `512 MiB` RAM, idle sleep after ~15 min, outbound SMTP ports `25`/`465`/`587` blocked). Tune defaults (`GUNICORN_THREADS=6`, `ARGON2_MAX_CONCURRENT=2`, `CELERY_SLA_MONITOR_SECONDS=180`, `CELERY_OUTBOX_POLL_SECONDS=180`, `keepalive.yml`, Brevo port `2525` or HTTPS API) keep the Free plan stable; upgrade to paid dedicated web + worker plans before production multi-user load. |
| `KT-R03` | **Medium** | Database Region Latency | Confirm Render production `DATABASE_URL` points to the **Singapore (`ap-southeast-1`)** Supabase pooler matching the Render Singapore service rather than `ap-south-1` to avoid cross-region round-trip amplification on synchronous auth and Celery polling. |
| `KT-R04` | **Low** | Public Landing Video Assets | Hero video media in `src/static/images/` (`rafieldopusnexus.mp4` ~43.5 MiB, `rafieldopusnexus.webm` ~19.3 MiB) increases initial public landing transfer size on cold connections; retain asset or move behind CDN/compressed streaming if strict public-page LCP targets apply. |
| `KT-R05` | **Low** | Production Runtime Env Hygiene | Verify Render environment sets `RUN_MIGRATIONS_ON_START=false` on stable deployments, private Supabase S3 `AWS_*` keys for `fieldops-uploads`, and valid `BrevoAPIEmailBackend` or port `2525` SMTP credentials. |
