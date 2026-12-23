# Changelog

Note: entries below record what shipped at each milestone. For current pinned versions, migration counts, and CI config, see [README.md](../README.md) and [HANDOVER_KT_AND_RISKS.md](HANDOVER_KT_AND_RISKS.md).

## [1.1.0-hardening] - 2026-12-01

### Security & Dependency Remediation
- **Dependency Lockfile Sync (`requirements.txt`, `requirements.lock`):** Upgraded pinned runtime packages to `Django==5.2.19`, `djangorestframework==3.18.3`, `pillow==13.0.0`, `celery==5.7.0`, `django-axes==9.1.0`, `gunicorn==27.0.1`, `psycopg==3.3.9`, `redis==8.2.0`, `reportlab==5.1.2`, and supporting libraries, clearing all 45 advisories reported by `pip-audit`.
- **Stored XSS Fix (`src/apps/ui/templatetags/ui_tags.py`):** Refactored `hierarchy_trail` to assemble parent links and current asset tags through Django's `format_html` and `format_html_join`, escaping user/DB values cleanly and removing unsafe string formatting inside `mark_safe`. Replaced `mark_safe` usage across `icon`, `component_health_badge`, and `sort_icon` with static-literal `format_html` / `SafeString`.
- **Webhook Delivery SSRF & Redirect Hardening (`src/apps/core/net.py`, `src/apps/core/api_views.py`, `src/apps/core/outbox.py`):**
  - Consolidated SSRF target URL validation (`validate_webhook_url`) into `apps.core.net` with IPv4-mapped IPv6 (`::ffff:127.0.0.1`), multicast, unspecified (`is_unspecified`), decimal/octal/hex host checks, metadata blocklist, and DNS resolution validation.
  - Enforced `validate_webhook_url` at outbound webhook dispatch time (`dispatch_webhooks`), preventing DNS rebinding or direct-DB bypasses.
  - Replaced default `urllib.request.urlopen` with an explicit HTTP/HTTPS-only `OpenerDirector` (`_build_webhook_opener`) disabling `file://`/`ftp://` schemes and blocking HTTP 30x redirects via `_NoRedirectHandler`.
- **Safe SQL Identifier Quoting (`src/apps/tenancy/services.py`):** Replaced f-string table interpolation in `permanently_delete_organization` with allow-list verification plus `psycopg.sql.Identifier` AST quoting, eliminating Bandit B608 exposure.

### Defect & Error-Handling Fixes
- **Assets UI (`src/apps/assets/views.py`):** Imported `ValidationError` from `django.core.exceptions` in `DocumentUploadView.post` so validation failures surface cleanly as flash error messages instead of raising `NameError`.
- **Inventory API & UI (`src/apps/inventory/api_views.py`, `src/apps/inventory/views.py`):** Imported `PermissionDenied as DomainPermissionDenied` (`WorkOrderPartViewSet.create`) and `PermissionDenied` (`PartRequestView.post`) so restricted roles receive HTTP 403 responses instead of HTTP 500 `NameError`.
- **Shadowed Symbols & Duplicate Keys (`src/apps/incidents/dashboard_views.py`, `src/apps/dashboards/views.py`, `src/apps/workorders/forms.py`, `src/apps/workorders/selectors.py`, `src/apps/workorders/serializers.py`):** Removed repeated `"service_dispatcher"` keys in `ROLE_TITLES`, eliminated shadowed `LaborForm.clean_description`, removed duplicate `work_orders_for` assignment and shadowed `WorkOrderTransitionSerializer`, and deduplicated late `services` imports.

### Lint, CI & Performance Engineering
- **Ruff Zero-Error Compliance:** Resolved all remaining lint errors across `src/`, `tests/`, and `manage.py` (`E402`, `E701`, `E731`, `E741`, `F405`, `F601`, `F811`, `F821`, `F841`, `B007`, `B017`, `B018`, `B905`, `I001`, `W293`).
- **CI Alignment (`.github/workflows/ci.yml`):** Extended `ci.yml` triggers to include `dev` alongside `main` and `staging`, and added `python manage.py spectacular --validate --file /dev/null` contract verification.
- **Performance Optimization & Load Benchmark (`src/apps/dashboards/metrics.py`, `scripts/k6_load_test.js`, `tests/test_api_query_budgets.py`):** Consolidated `get_assets_dashboard` asset counts from 3 queries into 1 conditional aggregate, added SQL query-budget & PostgreSQL `EXPLAIN` regression tests, and added reusable `k6` concurrency benchmark scripts.

### Verification Summary
- `ruff check src tests manage.py`: `0` errors.
- `pip-audit -r requirements.lock`: `0` known vulnerabilities.
- `bandit -r src -q -ll`: `0` High; `2` historical-migration static-string Medium notices (`0` in application code).
- `manage.py spectacular --validate`: `0` errors (`386` paths, `522` operations, `349` schemas).
- `pytest tests/`: `1,665` passed, `1` failed (`test_postgres_truncate_privilege_removal_verified` requires local PostgreSQL `CREATEROLE`), `79%` statement coverage.
- `pytest src/apps/assets/tests.py src/apps/sla/tests.py src/apps/workspace/tests.py`: `36` passed, `0` failed.

---

## [1.1.1-audit-remediation] — 2026-12-03

### Infrastructure, Worker Queueing & Deployment Config
- **Celery Queue Routing Alignment (`scripts/render_start.py`, `docker-compose.yml`):** Explicitly subscribed Celery workers to `-Q default,integrations` so integration webhook outbox tasks (`apps.core.tasks.process_integration_events`) execute alongside default queues. Verified via `tests/test_celery_schedule.py::CeleryWorkerQueueRoutingTests`.
- **Keepalive & Doc Cross-References (`.github/workflows/keepalive.yml`, `docs/DEPLOYMENT.md`, `docs/PROJECT_SOURCE_OF_TRUTH.md`):** Replaced unreachable `fieldops-nexus-web.onrender.com` URL references with `${{ vars.RENDER_HEALTH_URL }}` defaulting to `https://fieldops-vpd-nb4u.onrender.com/health/live/`, and replaced retired doc/script references with verified repository paths. Verified via `tests/test_docs_and_deploy_config.py`.

### Security & Production Runtime Hygiene
- **HTML Escaping (`src/apps/workspace/views.py`):** Wrapped `DomainError.message` inside `format_html` in the HTMX drawer 403 error response.
- **Query-Param JWT Removal (`src/apps/files/views.py`):** Disabled `?token=` query-parameter JWT authentication on file downloads (retaining session and `Authorization: Bearer` authentication).
- **Mock Introspection Cleanup (`src/apps/ui/utils.py`, `src/apps/rbac/services.py`):** Removed `unittest.mock` (`MagicMock`, `Mock`) imports and `is_client_mock`/`is_owner_mock` special-case flags from runtime authorization helpers. Verified via `tests/test_security_audit_remediation.py`.

### UI SVG Icon Migration & QA/E2E Stabilization
- **Inline SVG Icon Migration (`src/apps/ui/templatetags/ui_tags.py`, `10` templates across `incidents/`, `sla/`, `tenancy/`):** Replaced all 74 unloaded Bootstrap font `<i class="bi ...">` tags with inline SVG `{% icon %}` calls (and added 19 missing keys to `_ICONS`, including 11 previously falling back to `grid`). Verified via `tests/test_ui_icons_svg.py`.
- **Seed & Playwright E2E Stabilization (`prepare_qa_retest.py`, `seed_demo_data.py`, `reset_qa_*.py`, `tests/qa_playwright/`):** Fixed `ServiceProvider`/`CoverageAgreement`/`CoveredAsset` seed mismatches and nested-hierarchy creation error, ensured QA reset scripts honor shell `DATABASE_URL`, and updated brittle UUID/selector expectations across `tests/qa_playwright/`. Full Playwright suite passed **105/105** (`0` failed, `0` skipped).

---

## [1.2.0] — Performance, Schema Hardening & Public SEO Enhancements

### Query Optimization & Caching
- **Per-Request RBAC & JWT Memoization (`src/apps/rbac/`, `src/apps/accounts/`):** Cached membership/role permission lookups within request scope and batched JWT/org header authentication lookups.
- **Versioned API Read Cache & Dashboard Consolidation (`src/apps/core/read_cache.py`, `src/apps/dashboards/metrics.py`):** Added org-version-keyed response caching with mutation invalidation across work orders, incidents, SLA, sites, inventory, and dashboard aggregations, plus consolidated SQL count/metric queries across `sites`, `inventory`, `contracts`, and `dashboards`.
- **Read-Pure SLA Listing & Checklist Prefetch Reuse (`src/apps/sla/api_views.py`, `src/apps/checklists/services.py`, `src/apps/workorders/checklist_adapter.py`):** Eliminated implicit write side effects on `GET` breach endpoints, batched contract exports, and updated `checklist_blockers` / `get_checklist_status` to reuse prefetched `inspections` cleanly.
- **Render Free Thread & WSGI Tuning (`scripts/render_start.py`):** Configured Render startup Gunicorn with `gthread` (`WEB_CONCURRENCY=1`, `GUNICORN_THREADS=10` in `render.yaml`, default `12`) alongside `Django==5.2.20`. (The root `Dockerfile` runs Gunicorn with `--workers 3`.)

### Database Constraints & Composite Indexes
- **Integrity Constraints & Composite Indexes (`124` migrations across `21` first-party apps):** Reconciled legacy FK/nullability/precision constraints, added `CheckConstraint` guards on `Zone` and `WorkNote`, and added composite `(organization, ...)` / `(organization, created_at)` indexes across `workorders`, `sites`, `contracts`, `portal`, `checklists`, and `incidents`.

### Security, UI & Public SEO
- **Production Security & Media Guards (`src/apps/files/views.py`, `src/apps/accounts/`, `src/apps/ui/`):** Preserved client onboarding persistence, refresh-token revocation checks, strict media/platform access scoping, and production Celery broker guards.
- **Public SEO, Sitemap & Crawler Rules (`src/apps/ui/`, `src/config/urls.py`, `src/templates/public/`):** Added extensible `{% block seo %}` metadata blocks (meta description, robots directives, path-only canonical tags, Open Graph, and Twitter Card tags) while retaining `fetchpriority="high"` image preloads and deferred landing video loading; added deterministic `/sitemap.xml`, `public/sitemap.html`, and updated `/robots.txt`.

---

## [1.2.1] — Runtime Hardening, API Alias Routes & Documentation Suite

### Runtime & Free-Tier Performance Tuning
- **Fail-Closed Membership Helpers (`src/apps/ui/utils.py`):** Removed non-database membership fallback blocks in `is_technician_membership` and `is_client_membership` so non-DB objects always fail closed (`False`).
- **Redis-Backed Axes Lockout Handler (`src/config/settings/base.py`):** Automatically configures `axes.handlers.cache.AxesCacheHandler` backed by `login_throttle` Redis (with 2 s socket timeouts) when `REDIS_URL` is configured, eliminating per-login PostgreSQL attempt cleanup/reset overhead in production while retaining `AxesDatabaseHandler` fallback when Redis is unset.
- **Selective Celery Beat Fan-Out & Configurable Intervals (`src/config/settings/base.py`, `src/apps/sla/tasks.py`, `src/apps/sla/services.py`, `src/apps/maintenance/tasks.py`, `render.yaml`):** Made Beat monitor/outbox/maintenance intervals env-configurable (`CELERY_SLA_MONITOR_SECONDS`, `CELERY_OUTBOX_POLL_SECONDS`, `CELERY_MAINTENANCE_FANOUT_SECONDS`, defaulting `monitor-sla` and `process-integration-outbox` to `180 s` under Render), filtered `fan_out_sla_monitor` and `fan_out_maintenance` to active tenants with open trackings or active schedules, preloaded org `EscalationRule` records once per run, and skipped redundant 5-minute `last_checked_at` updates on unchanged SLA trackings.

### API Routing & Documentation Deliverables
- **PM Work-Order Generation & Client Status Endpoints (`src/apps/maintenance/api_views.py`, `src/apps/portal/api_views.py`, `src/apps/portal/api_urls.py`, `src/apps/tenancy/api.py`, `src/config/urls.py`):** Exposed `POST /api/v1/maintenance-plans/generate-work-orders/`, `POST /api/v1/maintenance-plans/{id}/generate-work-orders/`, `/api/v1/client/` routing alias, `GET /api/v1/client/status/` (and `/api/v1/portal/status/`), and `GET /api/v1/client/requests/{id}/status/` (and `/api/v1/portal/requests/{id}/status/`).
- **Module READMEs & Handover Documentation (`src/apps/*/README.md`, `docs/`):** Added dedicated `README.md` guides across all `21` modules in `src/apps/`, corrected API/test/link references across `README.md`, `docs/`, `docs/modules/`, and `docs/testing/`, and added `docs/RBAC_MATRIX.md`, `docs/OPERATIONS_ADMIN_GUIDE.md`, and `docs/HANDOVER_KT_AND_RISKS.md`.

---

## [1.2.2] - 2026-12-23

- **RBAC matrix v2 (`rbac/migrations/0003_sync_rbac_matrix_v2.py`):** Synced `12` system role templates across `102` registered permissions (`93` site-scoped, `9` org-wide; added `asset.category.view`, `inventory.warehouse.view`, `sla.profile.view`). Total migrations: `125`.
- **Submission cleanup (PR #83, `f08bd36`):** Removed obsolete standalone M03/hierarchy/QA setup scripts (`run_m03_*.py`, `verify_m03_api.py`, `verify_hierarchy_*.py`, `verify_phase[123]_*.py`, `seed_demo_asset.py`, `setup_qa_db.py`) and `.github/workflows/tests.yml`; kept SonarQube Cloud scanning in `.github/workflows/ci.yml` and Render health pings in `.github/workflows/keepalive.yml`.
- **Performance & caching (PRs #77 - #82):** Expanded read caching, batched RBAC bundle lookups and schedule warning checks, and removed redundant queries across `core`, `ui`, `accounts`, `incidents`, `workorders`, `contracts`, and `dashboards`.
- **Documentation sync:** Updated version references, migration/permission counts, RBAC matrix, CI notes, and removed stale script/test references and formatting noise across `README.md`, `docs/`, and `src/apps/*/README.md`.
