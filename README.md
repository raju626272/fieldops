# FieldOps Nexus — Enterprise Asset, Maintenance & Field Service ERP
## Hardened Release Build (`HPE-PRD-2026-FOPS02`)

[![Build & CI](https://img.shields.io/badge/ruff-0%20errors-brightgreen)](#)
[![Security Audit](https://img.shields.io/badge/pip--audit-0%20CVEs-brightgreen)](#)
[![Python Version](https://img.shields.io/badge/python-3.11%20%7C%203.12-blue)](https://www.python.org/)
[![Django Version](https://img.shields.io/badge/django-5.2.20%20LTS-green)](https://www.djangoproject.com/)
[![PostgreSQL](https://img.shields.io/badge/postgresql-16%20relational-blue)](https://www.postgresql.org/)

---

## 1. Project Overview

**FieldOps Nexus** is a multi-tenant enterprise ERP platform engineered for **VPD Technologies** to manage distributed facilities, multi-tier physical equipment hierarchies, preventive maintenance recurrence, incident response, field technician dispatch, inventory parts lifecycle, customer sign-off, and compliance auditability.

### Architecture & Hardening Highlights
* **Zero Mock Persistence**: 77 first-party relational models (`87` total Django models) backed by PostgreSQL (`124` Django migration files across `src/apps/*`).
* **Fail-Closed Multi-Tenancy**: Organization-scoped ORM managers, `TenantContextMiddleware`, and strict cross-tenant `404`/`403` isolation.
* **Fine-Grained RBAC**: `12` system role templates (Organization Owner plus 11 operational/client roles across `99` registered permissions) and least-privilege permission gates on HTML and REST views, backed by short-TTL Redis membership/permission caching.
* **Security Controls**: `django-axes` Redis/cache-backed HTTP 429 login throttling (with DB fallback when Redis is unset), JWT JTI/user revocation, delivery-time SSRF & HTTP redirect protection on webhook outbox delivery, auto-escaped HTML breadcrumbs, psycopg SQL identifier quoting, clean dependency lockfile (`0` CVEs via `pip-audit`), Content Security Policy middleware, and SSR-safe SEO/sitemap/robots crawler routes (`/sitemap/`, `/sitemap.xml`, `/robots.txt`).
* **Immutable Audit Trail**: Append-only `audit_auditlog` secured by PostgreSQL row triggers (`UPDATE`/`DELETE` blocked) and least-privilege DB role separation scripts (`scripts/harden_db_roles.py`).
* **OpenAPI 3.0.3 Contract**: `413` documented API paths, `557` operations, `350` component schemas (`0` OpenAPI validation errors).

---

## 2. Integrated Enterprise Modules (M01 – M15)

1. **M01 — Site & Location Master**: Multi-tier facilities, zones, service areas, operating calendars, and contact hierarchies.
2. **M02 — Asset Registry & Hierarchy**: Equipment tree parent-child relations, technical specifications, health rollups, and lifecycle states.
3. **M03 — Asset Identification**: Non-enumerable UUIDs, QR/barcode generation, label printing, and meter logging.
4. **M04 — Preventive Maintenance**: Time-based and meter-based recurrence engines, automated work order generation, and concurrency locks.
5. **M05 — Incidents & Service Requests**: Client/internal intake, duplicate detection, downtime tracking, triage pipeline, and work order conversion.
6. **M06 — Work Orders & Dispatch**: Complete state machine (`DRAFT` -> `PLANNED` -> `ASSIGNED` -> `DISPATCHED` -> `IN_PROGRESS` -> `ON_HOLD` -> `COMPLETED` -> `SUPERVISOR_REVIEW` -> `CLOSED` / `CANCELLED`), scheduling, and closure approval.
7. **M07 — Technician Workspace**: Mobile-responsive execution sheet, travel logging, labor recording, parts consumption, completion evidence, and digital sign-off.
8. **M08 — Checklists & Safety Inspections**: Dynamic inspection templates, scoring, photo verification, and mandatory completion gates.
9. **M09 — Inventory & Parts Requisitions**: Stock catalog, warehouse bins, stock reservations, parts issuance/returns, and double-entry ledger movements.
10. **M10 — Contracts & Coverage**: Vendor master (`ServiceProvider`), coverage agreements, exclusion rules, and export generators (CSV/XLSX/PDF).
11. **M11 — Service Level Agreements (SLA)**: Priority-based response/resolution timers, hold/pause tracking, and automated escalations.
12. **M12 — Notifications**: In-app notification center and asynchronous Celery email/webhook integration outbox.
13. **M13 — Client Service Portal**: Dedicated portal dashboard, restricted asset visibility, service request tracking, and closure confirmation.
14. **M14 — Operational Dashboards**: Real-time KPI aggregation, technician utilization, MTTR/MTBF calculations, and immutable report snapshots.
15. **M15 — Immutable Compliance Ledger**: Tamper-proof audit trail capturing actor, timestamp, IP, before/after diffs, and SHA-256 export archives.

---

## 3. Quickstart & Local Setup

### Option A: Docker Compose (Recommended)
```bash
python scripts/bootstrap_env.py                      # Generates .env with secure random keys
docker compose up -d --build                         # Starts web, db (PG 16), redis, worker, beat, nginx
docker compose exec web python manage.py migrate     # Applies all 124 migrations
docker compose exec -e FIELDOPS_ALLOW_DEMO_SEED=true web python manage.py seed_dev_demo
```
Access the application at `http://localhost:8080/`.

### Option B: Local Python `.venv` + PostgreSQL
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock
pip install pytest pytest-django pytest-cov ruff

# Launch PostgreSQL 16 container
docker run -d --name fieldops-pg -e POSTGRES_USER=fieldops -e POSTGRES_PASSWORD=fieldops -e POSTGRES_DB=fieldops -p 5432:5432 postgres:16-alpine

$env:DJANGO_SETTINGS_MODULE = 'config.settings.dev'
$env:DJANGO_SECRET_KEY = 'dev-secret-key-change-in-production'
$env:DATABASE_URL = 'postgres://fieldops:fieldops@localhost:5432/fieldops'
$env:PYTHONPATH = 'src'

python manage.py migrate
python manage.py seed_dev_demo
python manage.py runserver 8000
```

---

## 4. Demo User Accounts

Local development seeding (`python manage.py seed_dev_demo`) creates the default demo accounts sharing **`FieldOps-Dev-2026!`** (overridable via `FIELDOPS_DEMO_PASSWORD`):

| Login Email | Enterprise Role Persona | Scope & Visibility |
|---|---|---|
| `platform@fieldops.local` | Platform Super Admin | Global cross-organization platform console (`/platform/`) |
| `owner@demo.local` | Organization Owner | Full tenant access across all sites and modules |
| `admin@demo.local` | Organization Admin | User management, RBAC, sites, calendars, and facility config |
| `supervisor@demo.local` | Maintenance Supervisor | Work order review, closure approval, and site operations |
| `technician@demo.local` | Field Service Technician | Assigned work orders, travel log, parts consumption, workspace |

Full multi-role enterprise sample data (sites, asset hierarchy, and operational role accounts such as `asset.manager@apexindustrial.com`, `planner@apexindustrial.com`, `lead.technician@apexindustrial.com` with `Password123!`) can also be populated via `python scripts/seed_demo_data.py`, and module-level demos via `seed_phase1_demo`, `seed_checklists_demo`, `seed_m05_demo`, `seed_sla_demo`, and `seed_workorders`.

---

## 5. Verification, Quality & Load Benchmarking

```powershell
# Static lint, migration drift, deploy checks & OpenAPI contract
ruff check src tests manage.py
python manage.py makemigrations --check --dry-run
python manage.py check --deploy --fail-level ERROR
python manage.py spectacular --validate --file /dev/null

# Security & dependency audit
pip-audit -r requirements.lock
bandit -r src -q -ll

# Full automated suite + app-embedded tests
$env:DJANGO_SETTINGS_MODULE = 'config.settings.test'
$env:TEST_DATABASE_URL = 'postgres://fieldops:fieldops@127.0.0.1:5432/fieldops'
python -m pytest tests/ --ignore=tests/qa_playwright -q --tb=short
foreach ($app in 'assets', 'sla', 'workspace') { python -m pytest "src/apps/$app/tests.py" -q --tb=short }

# Concurrent HTTP load benchmark (k6)
k6 run scripts/k6_load_test.js
```

**Latest Verified Baseline (PostgreSQL test suite; dependencies pinned in `requirements.lock` including `Django==5.2.20`):**
- **Test Suite (`tests/ --ignore=tests/qa_playwright`):** `1,792` passed, `1` skipped (`tests/test_db_role_hardening.py::test_postgres_truncate_privilege_removal_verified` skips locally when the DB role lacks `SUPERUSER`/`CREATEROLE`).
- **App-Embedded Suites (`src/apps/{assets,sla,workspace}/tests.py`):** `36` passed (`8` assets, `24` sla, `4` workspace), `0` failed.
- **Playwright Browser E2E Suite (`tests/qa_playwright/`):** `16` `test_*.py` Playwright test suites (`18` Python files total) maintained separately (`pytest tests/qa_playwright`).
- **Static, Migration & OpenAPI Checks:** `ruff check src tests manage.py` = `0` errors; `manage.py makemigrations --check --dry-run` = clean; `manage.py check --deploy --fail-level ERROR` = `0` errors; `manage.py spectacular --validate` = `0` errors across `413` paths / `557` operations / `350` schemas.

---

## 6. Reference Documentation

* [Release Changelog](docs/CHANGELOG.md)
* [Requirements Traceability Matrix](docs/REQUIREMENTS_TRACEABILITY_MATRIX.md)
* [Architecture Guide](docs/ARCHITECTURE.md)
* [Auth & RBAC Foundation](docs/AUTH_RBAC_FOUNDATION.md)
* [RBAC Permission Matrix](docs/RBAC_MATRIX.md)
* [Domain Model](docs/DOMAIN_MODEL.md)
* [Deployment & Production Hardening](docs/DEPLOYMENT.md)
* [Operations & Admin Guide](docs/OPERATIONS_ADMIN_GUIDE.md)
* [Handover, KT & Risks Register (includes all 21 `src/apps/*/README.md` guides)](docs/HANDOVER_KT_AND_RISKS.md)
* [Architectural Decisions Log](docs/DECISIONS.md)
* [Master Business Workflow](docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md)
