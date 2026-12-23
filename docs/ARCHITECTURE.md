# Architecture

```
Browser / API client -> Nginx 1.27 (TLS, rate limits, headers) -> Gunicorn 27 (Django 5.2.20 + DRF 3.18.3)
                                                                    |-> PostgreSQL (business data, audit trigger)
                                                                    |-> Redis 7 (cache, Celery broker, axes lockout)
Celery 5.7 worker + beat (same image) -> PostgreSQL / Redis / Brevo SMTP or API
```

## Request pipeline (tenant + RBAC)
1. `RequestIdMiddleware` attaches `X-Request-ID` for log correlation.
2. Session or JWT authenticates the user (`FieldOpsAuthenticationMiddleware` / `FieldOpsJWTAuthentication`).
3. `TenantContextMiddleware` starts each request in `NO_TENANT` mode (tenant querysets return empty), then resolves the session's active organization against the user's `ACTIVE` memberships. On API routes, `TenantAPIMixin` does the same using the `X-Organization` header.
4. Suspended organizations or non-member selections return `403` (`organization_suspended` / `not_a_member`).
5. Permission checks run through `rbac.services.has_permission(membership, code, site)` (HTML: `TenantPermissionMixin`, API: `HasOrgPermission` + `permission_map`).
6. Object access goes through tenant-scoped managers (`TenantManager`); other tenants' IDs return `404`.
7. Service functions validate state transitions via `core.workflow.StateMachine`, execute inside `transaction.atomic()`, and write `AuditLog` entries in the same transaction.

## Layers
`views` / `api_views` (thin) -> `services` (business rules, transactions, audit) -> `models`; read queries live in `selectors`. Background work runs in `tasks.py` (Celery) wrapped in `tenant_context(org)`.

## Platform vs tenant
The platform console (`/platform/`, `/api/v1/platform/`) runs in `PLATFORM` mode for users with `is_platform_admin=True` and exposes organization management and cross-org audit views only. Tenant routes do not grant access to platform admins without an active membership. `/admin/` is not mounted; it redirects to `/platform/organizations/` for platform admins or `/app/` for tenant users.

## Frontend
Server-rendered Django templates using `shell.html` (permission-filtered sidebar from `ui.navigation`, org switcher, search, notification bell via HTMX) and reusable partials under `src/templates/components/`. Static vendor libraries live in `src/static/lib/` (Bootstrap `5.3.3`, HTMX `2.0.4`, `@zxing/library 0.21.3`, `animejs 3.2.2`, `swagger-ui-dist 5.18.2`, `redoc 2.2.0`).

## Operations
JSON logs go to stdout with `request_id`. Health probes sit at `/health/live/` and `/health/ready/` (DB + cache). The container runs as non-root user `app` (uid `10001`). Local/staging uses Docker Compose; production uses `render.yaml` (`scripts/render_start.py`) with Supabase PostgreSQL and Redis. `.github/workflows/ci.yml` runs SonarQube Cloud scanning when `SONAR_TOKEN` is set; lint, migrations, OpenAPI, security, and pytest checks are run locally (see `README.md`).
