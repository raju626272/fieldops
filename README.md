# FieldOps Nexus

Multi-tenant asset, maintenance, and field service management application built with Django and PostgreSQL.

- Python: `3.12` (`requires-python >= 3.11`, tested on `3.12.8`, Docker = `python:3.12-slim`)
- Django: `5.2.20` (`djangorestframework==3.18.3`, `drf-spectacular==0.30.0`, `celery==5.7.0`)
- Database / Cache: PostgreSQL `16` (`postgres:16-alpine` locally, Supabase PG `17` **free tier** on live deployment), Redis `7` (`redis:7-alpine` locally, Render Key Value **free tier**, Python client `redis==8.2.0`)
- Frontend: server-rendered Django templates, Bootstrap `5.3.3`, HTMX `2.0.4`, inline SVG icons (no runtime CDN)
- Spec reference: `HPE-PRD-2026-FOPS02`

## Overview

FieldOps Nexus manages multi-site facilities, equipment hierarchies, preventive maintenance schedules, incidents and service requests, work order dispatch, field technician execution, inspections, spare parts inventory, contracts/warranties, SLAs, QR/barcode asset identification, a client portal, operational dashboards, and an append-only audit log.

Key implementation details:
- **Persistence:** `77` concrete first-party Django models (`80` including abstract base classes `BaseModel`, `TenantOwnedModel`, and `_AppendOnly`) with `125` migrations across `21` apps in `src/apps/`.
- **Multi-tenancy:** Organization-scoped ORM managers (`TenantManager`), `TenantContextMiddleware`, and `TenantAPIMixin`. Queries fail closed when no tenant context is active; cross-tenant lookups return `404` or `403`.
- **RBAC:** `12` system role templates (`owner` plus `11` operational/client roles) over `102` registered permissions (`93` site-scoped, `9` org-wide) with short-TTL Redis caching (`MATRIX_VERSION = 2026.12.21-rbac-v2`).
- **Security:** `django-axes==9.1.0` HTTP 429 login throttling (Redis cache handler when `REDIS_URL` is set, DB fallback otherwise), Argon2id password hashing with concurrency cap, JWT revocation, webhook SSRF/redirect checks, Content Security Policy middleware, and `psycopg.sql.Identifier` quoting for tenant deletion.
- **Audit log:** Append-only `audit_auditlog` table protected by PostgreSQL row triggers blocking `UPDATE`/`DELETE`, plus least-privilege DB role split via `scripts/harden_db_roles.py`.
- **OpenAPI schema:** Served at `/api/v1/schema/`, `/api/v1/docs/` (Swagger UI), and `/api/v1/redoc/`.

## Modules (M01 - M15)

1. **M01 - Site & Location (`sites`):** Sites, zones, service areas, operating calendars, holidays, and contacts.
2. **M02 - Asset Registry (`assets`):** Asset records, categories, custom attributes, status history, documents, and meters.
3. **M03 - Asset Hierarchy (`assets`):** Parent-child component trees (`AssetComponent`), cycle checks, depth limit (8), and health rollups.
4. **M04 - Preventive Maintenance (`maintenance`):** Time-based and meter-based recurrence schedules, collapse policy for missed cycles, and work order generation.
5. **M05 - Incidents & Service Requests (`incidents`):** Intake, duplicate detection, triage, downtime tracking, comments, and conversion to work orders.
6. **M06 - Work Orders (`workorders`):** State machine (`DRAFT -> PLANNED -> ASSIGNED -> DISPATCHED -> IN_PROGRESS -> ON_HOLD -> COMPLETED -> SUPERVISOR_REVIEW -> CLOSED` / `CANCELLED`), scheduling, labor/material records, and closure review.
7. **M07 - Technician Workspace (`workspace`):** Mobile-friendly execution queue, travel logs, field notes, parts consumption, evidence upload, shifts, and sign-off.
8. **M08 - Checklists & Inspections (`checklists`):** Versioned templates, typed items, findings, required evidence, and work order completion gates.
9. **M09 - Inventory (`inventory`):** Parts catalog, warehouses, stock balances, reservations, issue/return/transfer/adjust flows, and append-only `StockMovement` ledger.
10. **M10 - Contracts & Coverage (`contracts`):** Service providers, warranties/AMCs, exclusions, eligibility checks, and CSV/XLSX/PDF exports.
11. **M11 - SLA & Escalation (`sla`):** Response/resolution targets by priority, pause states, breach tracking, and escalation rules.
12. **M12 - Asset Identification (`identification`):** Opaque QR and Code 128 barcode tokens, label printing, and scan-to-incident logging.
13. **M13 - Client Portal (`portal`):** Restricted requester portal with asset visibility grants, request tracking, attachments, and resolution confirmation.
14. **M14 - Dashboards (`dashboards`):** PostgreSQL-aggregated KPIs (MTTR, MTBF, downtime, utilization, PM compliance, parts consumption) and daily `ReportSnapshot` archives.
15. **M15 - Audit & Compliance (`audit`):** Site-scoped audit viewer, compliance reports, and CSV/XLSX/PDF/ZIP exports with SHA-256 manifests.

## Local Setup

### Docker Compose
```bash
python scripts/bootstrap_env.py
docker compose up -d --build
docker compose exec web python manage.py migrate
docker compose exec -e FIELDOPS_ALLOW_DEMO_SEED=true web python manage.py seed_dev_demo
```
The stack starts `db` (Postgres 16), `redis` (Redis 7), `migrate`, `web` (Gunicorn on port 8000), `worker` (Celery `-Q default,integrations`), `beat`, and `nginx` (port 8080). Open `http://localhost:8080/`.

### Local Python virtualenv + PostgreSQL
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.lock
pip install pytest pytest-django pytest-cov ruff

docker run -d --name fieldops-pg -e POSTGRES_USER=fieldops -e POSTGRES_PASSWORD=fieldops -e POSTGRES_DB=fieldops -p 5432:5432 postgres:16-alpine

$env:DJANGO_SETTINGS_MODULE = 'config.settings.dev'
$env:DJANGO_SECRET_KEY = 'dev-secret-key-change-in-production'
$env:DATABASE_URL = 'postgres://fieldops:fieldops@localhost:5432/fieldops'
$env:PYTHONPATH = 'src'

python manage.py migrate
python manage.py seed_dev_demo
python manage.py runserver 8000
```

## Demo Accounts

`python manage.py seed_dev_demo` creates default accounts using the password `FieldOps-Dev-2026!` (override with `FIELDOPS_DEMO_PASSWORD`):

| Email | Role | Scope |
|---|---|---|
| `platform@fieldops.local` | Platform Super Admin | Cross-org platform console (`/platform/`) |
| `owner@demo.local` | Organization Owner | Full tenant access across all sites |
| `admin@demo.local` | Organization Admin | Users, roles, sites, calendars, and org config |
| `supervisor@demo.local` | Maintenance Supervisor | Work order review, closure approval, site ops |
| `technician@demo.local` | Field Service Technician | Assigned work orders, travel logs, parts usage |

For larger multi-role sample data (`Password123!`), run `python scripts/seed_demo_data.py`. Module-level seed commands also exist: `seed_phase1_demo`, `seed_checklists_demo`, `seed_m05_demo`, `seed_sla_demo`, and `seed_workorders`.

## Checks & Tests

```powershell
# Lint, migrations, deploy checks, and OpenAPI schema
ruff check src tests manage.py
python manage.py makemigrations --check --dry-run
python manage.py check --deploy --fail-level ERROR
python manage.py spectacular --validate --file /dev/null

# Security checks (optional, requires tools installed)
pip-audit -r requirements.lock
bandit -r src -q -ll

# Pytest suite (PostgreSQL required)
$env:DJANGO_SETTINGS_MODULE = 'config.settings.test'
$env:TEST_DATABASE_URL = 'postgres://fieldops:fieldops@127.0.0.1:5432/fieldops'
python -m pytest tests/ --ignore=tests/qa_playwright -q --tb=short
python -m pytest src/apps/assets/tests.py src/apps/sla/tests.py src/apps/workspace/tests.py -q --tb=short

# Playwright browser tests
pytest tests/qa_playwright

# Load test
k6 run scripts/k6_load_test.js
```

Test layout: `tests/` contains `173` non-Playwright `test_*.py` files, `tests/qa_playwright/` contains `16` `test_*.py` files (`18` Python files total), and `src/apps/{assets,sla,workspace}/tests.py` hold app-level suites. Note that `tests/test_db_role_hardening.py::test_postgres_truncate_privilege_removal_verified` skips locally when the DB role lacks `SUPERUSER`/`CREATEROLE`.

CI note: `.github/workflows/ci.yml` currently runs SonarQube Cloud analysis when `SONAR_TOKEN` is configured; `.github/workflows/keepalive.yml` pings `/health/live/` every 5 minutes. Run lint, migration, OpenAPI, and pytest checks locally before pushing.

Hosting note: The live Render deployment (`https://fieldops-9j45.onrender.com`), Redis Key Value store, and Supabase database run on **free tiers** (`0.1 vCPU`, `512 MiB` RAM, idle sleep after ~15 min). **Always-on Celery worker & Beat background jobs do not run reliably on Render Free** because they share the web container and stop whenever it sleeps; upgrade to paid dedicated web and Celery worker services for production workloads.

## Docs

- [Changelog](docs/CHANGELOG.md)
- [Requirements Traceability Matrix](docs/REQUIREMENTS_TRACEABILITY_MATRIX.md)
- [Architecture](docs/ARCHITECTURE.md)
- [Auth & RBAC Foundation](docs/AUTH_RBAC_FOUNDATION.md)
- [RBAC Matrix](docs/RBAC_MATRIX.md)
- [Domain Model](docs/DOMAIN_MODEL.md)
- [Deployment](docs/DEPLOYMENT.md)
- [Operations & Admin Guide](docs/OPERATIONS_ADMIN_GUIDE.md)
- [Handover, KT & Risks](docs/HANDOVER_KT_AND_RISKS.md)
- [Decisions Log](docs/DECISIONS.md)
- [Master Business Workflow](docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md)
