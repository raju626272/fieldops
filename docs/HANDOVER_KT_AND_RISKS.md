# Handover, KT & Risks

Summary of architecture, app-level docs across all 21 Django apps, verification checks, security controls, and open operational risks.

## 1. System overview

- **Stack:** Python `3.12` (`.python-version` `3.12.8`, Docker `python:3.12-slim`), Django `5.2.20`, DRF `3.18.3`, `drf-spectacular==0.30.0`, `djangorestframework_simplejwt==5.5.1`, `django-axes==9.1.0`, PostgreSQL `16` locally / Supabase PG `17` in production (`fieldops` schema), Redis `7` (`redis==8.2.0` Python client), Celery `5.7.0`, Gunicorn `27.0.1`, WhiteNoise `6.12.0`, Bootstrap `5.3.3` + HTMX `2.0.4`, `reportlab==5.1.2`, `openpyxl==3.1.5`, `segno==1.6.6`, `python-barcode==0.16.1`.
- **Reference docs:**
  - [Root README](../README.md): local setup, demo accounts, and test commands.
  - [Architecture](ARCHITECTURE.md): request pipeline, tenant isolation, platform vs tenant routes, frontend stack.
  - [Domain Model](DOMAIN_MODEL.md): models (`77` concrete), migrations (`125`), constraints, and seeding.
  - [RBAC Matrix](RBAC_MATRIX.md): `12` system roles x `102` permissions (`MATRIX_VERSION = 2026.12.21-rbac-v2`).
  - [Operations & Admin Guide](OPERATIONS_ADMIN_GUIDE.md): user/org admin, DB role split, backups, Celery Beat, Redis/Axes/email/S3, troubleshooting.
  - [Deployment](DEPLOYMENT.md): Docker Compose, Render Free setup, Supabase S3, DB hardening.
  - [Source of Truth](PROJECT_SOURCE_OF_TRUTH.md), [Decisions Log](DECISIONS.md), and [Requirements Traceability Matrix](REQUIREMENTS_TRACEABILITY_MATRIX.md).

## 2. Module index (21 apps)

Every app under `src/apps/` has a `README.md` listing its models, permissions, services, tasks, commands, routes, and tests.

### Foundation and UI (`7` apps)

| App | Guide | Responsibility |
|---|---|---|
| `core` | [`src/apps/core/README.md`](../src/apps/core/README.md) | `TenantOwnedModel`, `TenantManager`, `StateMachine`, `RequestIdMiddleware`, `IntegrationEvent` outbox, Brevo email backend |
| `accounts` | [`src/apps/accounts/README.md`](../src/apps/accounts/README.md) | Custom `User`, session + JWT auth, concurrency-capped Argon2id hasher, `django-axes` hooks, invitations |
| `tenancy` | [`src/apps/tenancy/README.md`](../src/apps/tenancy/README.md) | `Organization`, `Membership`, tenant middleware & DRF mixin, scheduled deletion |
| `rbac` | [`src/apps/rbac/README.md`](../src/apps/rbac/README.md) | `102`-code permission catalog, `12` system role templates, short-TTL Redis cache & invalidation |
| `files` | [`src/apps/files/README.md`](../src/apps/files/README.md) | `Attachment` storage (local or private Supabase S3) and per-target download guards |
| `notifications` | [`src/apps/notifications/README.md`](../src/apps/notifications/README.md) | In-app notifications, email wrapper, header unread badge |
| `ui` | [`src/apps/ui/README.md`](../src/apps/ui/README.md) | `shell.html`, permission-filtered nav registry, HTMX switchers/search, public pages |

### Domain apps (`14` apps, M01 - M15)

| Module ID | App | Code Guide | Spec |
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

## 3. CI and verification

- **GitHub Actions (`.github/workflows/`):**
  - [`ci.yml`](../.github/workflows/ci.yml): SonarQube Cloud scan when `SONAR_TOKEN` is configured.
  - [`keepalive.yml`](../.github/workflows/keepalive.yml): scheduled `/health/live/` probe every 5 minutes for Render.
  - Note: automated pytest/ruff/pip-audit CI workflows (including the former `tests.yml`) were removed in PR #83 (`f08bd36`); run those checks locally before releases.
- **Test suites:** `173` non-Playwright `test_*.py` files under `tests/`, `3` app-embedded suites in `src/apps/{assets,sla,workspace}/tests.py`, and `16` Playwright `test_*.py` files under `tests/qa_playwright/` (`run_multi_browser.py` covers Chrome/Edge/Firefox).
- **Pre-release checks:**
  - `python manage.py makemigrations --check --dry-run`
  - `DJANGO_SETTINGS_MODULE=config.settings.prod python manage.py check --deploy --fail-level ERROR`
  - `python manage.py spectacular --validate --file /dev/null`
  - `ruff check src tests manage.py`
  - `pip-audit -r requirements.lock` and `bandit -r src -q -ll`

## 4. Security controls

| Area | Implementation | Code / Reference |
|---|---|---|
| Tenant isolation | `TenantManager` fails closed without an active `tenant_context` | `src/apps/core/tenant.py`, `src/apps/tenancy/middleware.py`, `src/apps/tenancy/api.py` |
| RBAC & site scope | `102` registered permissions (`93` site-scoped, `9` org-wide) checked on HTML, DRF, and object layers | `src/apps/rbac/services.py`, `src/apps/ui/mixins.py`, `src/apps/core/apiutils.py`, [RBAC_MATRIX.md](RBAC_MATRIX.md) |
| Passwords & lockout | Argon2id (`ARGON2_MAX_CONCURRENT` semaphore) + `django-axes` Redis `AxesCacheHandler` (DB fallback when Redis is unset) | `src/apps/accounts/hashers.py`, `src/config/settings/base.py` |
| Audit immutability | Append-only `AuditLog` with PostgreSQL trigger `audit_auditlog_immutable` + `fieldops_app` role split | `src/apps/audit/models.py`, [`scripts/harden_db_roles.py`](../scripts/harden_db_roles.py) |
| File downloads | Private Supabase S3 bucket (`fieldops-uploads`) + per-target authorization checks before streaming | `src/apps/files/access.py`, `src/apps/files/views.py` |
| Export safety | Formula-injection prefix neutralization in CSV/XLSX and SHA-256 manifests in ZIP evidence packs | `src/apps/audit/exports.py`, `src/apps/audit/evidence.py`, `src/apps/contracts/exports.py` |

## 5. Open operational risks

| Risk ID | Severity | Area | Status & action |
|---|---|---|---|
| `KT-R01` | High | DB privilege split | Confirm [`scripts/harden_db_roles.py`](../scripts/harden_db_roles.py) has been run on production Supabase (`rnfguqxrrbrjtqhwjlbo`) so `fieldops_app` cannot `TRUNCATE audit_auditlog`. Rotate the Supabase `postgres` admin password and delete any unused paused `ap-south-1` project. |
| `KT-R02` | Medium | Hosting tier & Celery | [`render.yaml`](../render.yaml) runs on **Render Free tier** (`0.1 vCPU`, `512 MiB` RAM, idle sleep after ~15 min, SMTP ports `25`/`465`/`587` blocked), alongside free-tier Redis and Supabase. **Always-on Celery worker & Beat background jobs are not guaranteed on Render Free** because Celery shares the web container and stops whenever it sleeps. Current settings (`WEB_CONCURRENCY=1`, `GUNICORN_THREADS=10`, `ARGON2_MAX_CONCURRENT=2`, `CELERY_SLA_MONITOR_SECONDS=180`, `CELERY_OUTBOX_POLL_SECONDS=180`, `keepalive.yml`, Brevo port `2525` or HTTPS API) keep it within Free limits; move to paid dedicated web + separate worker instances for production use. |
| `KT-R03` | Medium | DB region latency | Confirm production `DATABASE_URL` uses the **Singapore (`ap-southeast-1`)** Supabase pooler matching the Render Singapore service rather than `ap-south-1` to avoid cross-region latency on auth and Celery tasks. |
| `KT-R04` | Low | Landing page video size | Hero video assets in `src/static/images/` (`rafieldopusnexus.mp4` ~43.5 MiB, `rafieldopusnexus.webm` ~19.3 MiB) increase cold transfer size. Move to a CDN or compressed stream if tighter LCP targets are required. |
| `KT-R05` | Low | Production env hygiene | Verify Render sets `RUN_MIGRATIONS_ON_START=false` on steady deploys, `AWS_*` keys for `fieldops-uploads`, and valid `BrevoAPIEmailBackend` or port `2525` SMTP credentials. |
