# Operations & Administration Guide

Operator runbook covering tenant/user/role administration, Supabase PostgreSQL provisioning and backup/restore, Celery/Redis asynchronous operations, Render runtime tuning, and incident troubleshooting. For base topology and initial environment provisioning, see [DEPLOYMENT.md](DEPLOYMENT.md) and [ARCHITECTURE.md](ARCHITECTURE.md).

---

## 1. Platform & Tenant Administration

> **No Django Admin:** `/admin/` is intentionally not mounted in `src/config/urls.py`. Platform administration runs exclusively through `/platform/` and `/api/v1/platform/` for accounts with `is_platform_admin=True`.

### 1.1 Organization & User Lifecycle

1. **Create organization (Platform Admin):** Navigate to `/platform/organizations/` (or call `/api/v1/platform/organizations/`). Creating an organization seeds its 12 system role templates and provisions an owner invitation.
2. **Invite & activate tenant users:** Organization Owners and Admins (`user.invite`, `user.update`, `user.deactivate`) invite members within the active tenant (`/app/users/`). Invited users hold `Membership.Status.INVITED` until activation (`activate_pending_memberships` on acceptance/login).
3. **Resynchronize system roles across organizations:** When role templates change in code (`src/apps/rbac/role_templates.py`), apply updates across all tenants with:
   ```powershell
   python manage.py resync_system_roles                 # sync all orgs, prune excess system-role perms
   python manage.py resync_system_roles --no-prune      # additive sync only
   python manage.py resync_system_roles --org <slug>    # target a single organization
   ```
   See [RBAC_MATRIX.md](RBAC_MATRIX.md) for the full 12-role x 102-permission matrix.
4. **External Client Portal access:** Grant requester portal access (`PortalAccount` + `PortalAssetGrant`) via `/app/portal/accounts/` or synchronize asset grants with:
   ```powershell
   python manage.py grant_portal_assets
   ```
5. **Scheduled organization deletion:** Soft-deleted/scheduled tenant removals are processed hourly by the `process-scheduled-organization-deletions` Celery Beat task (`apps.tenancy.tasks.process_scheduled_deletions`).

### 1.2 Seeding Demo & QA Verification Environments

- **Local development seed** (refuses to run when `DEBUG` is off unless `FIELDOPS_ALLOW_DEMO_SEED=true`):
  ```powershell
  python manage.py seed_dev_demo
  ```
- **Module-specific demo seeders:** `seed_phase1_demo`, `seed_checklists_demo`, `seed_m05_demo`, `seed_sla_demo`, `seed_workorders`, `seed_user_roles`.
- **Full production-style demo seed script:** `python scripts/seed_demo_data.py`.
- **QA retest preparation:** `python manage.py prepare_qa_retest [--skip-seed]` (purges unlinked temporary test artifacts via `cleanup_fuzzed_providers --include-bapi` before seeding baseline records).

---

## 2. Database Operations & Security (Supabase PostgreSQL 17)

### 2.1 Provisioning & Least-Privilege Role Split

FieldOps tables reside inside a dedicated `fieldops` schema (excluded from Supabase's `public` schema Data API) and enforce append-only audit logging (`audit_auditlog_immutable` trigger).

1. **Generate `.env.prod` secrets locally** (`scripts/bootstrap_prod_env.py`, git-ignored).
2. **Provision schema & `fieldops_app` role once:**
   ```powershell
   python scripts/provision_supabase.py
   ```
3. **Separate runtime DML vs migration DDL roles (`scripts/harden_db_roles.py`):**
   - `fieldops_migrator` owns schema `fieldops` and all tables/sequences (`python manage.py migrate --noinput`).
   - `fieldops_app` receives `USAGE` on schema, `SELECT/INSERT/UPDATE/DELETE` on tables, and `USAGE/SELECT` on sequences — with **no** `TRUNCATE`, `CREATE`, `REFERENCES`, `TRIGGER`, `SUPERUSER`, `BYPASSRLS`, `CREATEROLE`, or `CREATEDB`.
   ```powershell
   python scripts/harden_db_roles.py --schema fieldops
   ```
   Verify privileges as documented in [DEPLOYMENT.md](DEPLOYMENT.md): `has_table_privilege('fieldops_app', 'fieldops.audit_auditlog', 'TRUNCATE')` must return `false`.

### 2.2 Backup, Restore & Migration Discipline

- **Schema-scoped backup:**
  ```bash
  pg_dump "$SUPABASE_ADMIN_DATABASE_URL" -Fc -n fieldops -f fieldops_$(date +%Y%m%d).dump
  ```
- **Restore verification:** Restore into an empty target database (`pg_restore -d <target_url> --no-owner --role=fieldops_migrator fieldops_*.dump`), verify `audit_auditlog_immutable` trigger presence, and validate Django schema alignment:
  ```bash
  python manage.py migrate --check --noinput
  python manage.py makemigrations --check --dry-run
  ```
- **Safe zero-downtime migrations:** Keep `RUN_MIGRATIONS_ON_START=false` on steady Render web deployments (`scripts/render_start.py`) and execute `manage.py migrate --noinput` explicitly using `fieldops_migrator` credentials before traffic rollover.

### 2.3 Region & Connection Pooling Alignment

- Render web/worker services in **Singapore** should point `DATABASE_URL` to the Supabase **Singapore (`ap-southeast-1`)** pooler (`aws-0-ap-southeast-1.pooler.supabase.com:5432`, user `fieldops_app.<project_ref>?sslmode=require`) rather than `ap-south-1`. Cross-region RTT (`~60-120 ms` per query) multiplies synchronously across Django middleware, session auth, and Celery tasks.
- Default connection persistence is tuned via `DB_CONN_MAX_AGE` (`60` seconds in `render.yaml`) with `CONN_HEALTH_CHECKS` enabled in production settings.

---

## 3. Asynchronous Runtime, Celery Beat & Render Operations

### 3.1 Process Topology & Queues

- **Local Docker Compose (`docker-compose.yml`):** Dedicated `web` (Gunicorn, `3` workers), `worker` (`celery -A config worker -Q default,integrations -l info`), `beat` (`celery -A config beat -l info --schedule /tmp/celerybeat-schedule`), `nginx`, `db`, and `redis`.
- **Render Free (`render.yaml` + `scripts/render_start.py`):** Runs both Gunicorn and a combined Celery worker + embedded Beat scheduler (`-Q default,integrations`, concurrency `1`) under a fail-fast supervisor inside one container (`512 MiB` RAM, `0.1 vCPU` shared).
  - `render.yaml` concurrency guards: `WEB_CONCURRENCY=1`, `GUNICORN_THREADS=10` (`scripts/render_start.py` defaults to `12`), `ARGON2_MAX_CONCURRENT=2` (caps simultaneous `19 MiB` native Argon2id hashes inside the `512 MiB` container).
  - Keepalive: [`.github/workflows/keepalive.yml`](../.github/workflows/keepalive.yml) pings `https://fieldops-9j45.onrender.com/health/live/` every 5 minutes to reduce Render Free idle sleep windows.

### 3.2 Periodic Beat Schedule & Environment Controls

| Beat Task Name | Celery Task Path | Default Cadence | Render Default / Env Override | Notes / Pruning |
|---|---|---|---|---|
| `monitor-sla` | `apps.sla.tasks.fan_out_sla_monitor` | `60s` | `180s` (`CELERY_SLA_MONITOR_SECONDS`) | Dispatches only active orgs with open/at-risk/breached `SLATracking` rows |
| `process-integration-outbox` | `apps.core.tasks.process_integration_events` | `30s` | `180s` (`CELERY_OUTBOX_POLL_SECONDS`) | Processes pending/retryable transactional `IntegrationEvent` rows |
| `generate-due-maintenance` | `apps.maintenance.tasks.fan_out_maintenance` | `900s` | `900s` (`CELERY_MAINTENANCE_FANOUT_SECONDS`) | Dispatches only active orgs with active `MaintenanceSchedule` rows |
| `process-scheduled-organization-deletions` | `apps.tenancy.tasks.process_scheduled_deletions` | `3600s` | `3600s` | Executes due scheduled organization deletions |
| `inventory-reorder-alerts` | `apps.inventory.tasks.fan_out_reorder_alerts` | `21600s` (6h) | `21600s` | Fan-out reorder threshold checks per active org |
| `contract-renewal-alerts` | `apps.contracts.tasks.fan_out_renewal_alerts` | `43200s` (12h) | `43200s` | Fan-out upcoming coverage agreement expiry alerts |
| `clear-expired-sessions` | `apps.core.tasks.clear_expired_sessions` | `86400s` (24h) | `86400s` | Purges expired Django DB sessions |
| `archive-report-snapshots` | `apps.dashboards.tasks.archive_periodic_report_snapshots` | `86400s` (24h) | `86400s` | Captures periodic `ReportSnapshot` records (skips orgs lacking an active owner) |

---

## 4. Redis, Email Delivery & Private File Storage

### 4.1 Redis Cache & `django-axes` Lockout Handling

- **Caches (`src/config/settings/base.py`):** Default cache and `login_throttle` cache connect to `REDIS_URL` with `2s` socket/connect timeouts so Redis blips do not hang web workers.
- **Brute-force protection:** When `REDIS_URL` resolves to RedisCache, `AXES_HANDLER` automatically selects `axes.handlers.cache.AxesCacheHandler` backed by `login_throttle`. This eliminates synchronous PostgreSQL writes and periodic `axes` table cleanup scans during every login request (retaining `AxesDatabaseHandler` fallback when Redis is absent).

### 4.2 Email Delivery on Render Free

- Render Free blocks outbound SMTP on ports `25`, `465`, and `587` (`TimeoutError(110)`).
- Configure Brevo relay on **port `2525`** or use the HTTPS API backend (`EMAIL_BACKEND=apps.core.email.BrevoAPIEmailBackend`), keeping `EMAIL_TIMEOUT=20` so failed relays fail quickly rather than blocking Celery workers.

### 4.3 Private Object Storage (Supabase S3)

- Production stores uploads (asset documents, inspection/work-order evidence, incident attachments) in private bucket `fieldops-uploads` (`UPLOAD_MAX_BYTES=10485760`):
  - `AWS_STORAGE_BUCKET_NAME=fieldops-uploads`
  - `AWS_S3_ENDPOINT_URL=https://<project-ref>.storage.supabase.co/storage/v1/s3`
  - `AWS_S3_REGION_NAME=ap-southeast-1`
  - `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY` (set in Render environment only)
- Downloads never bypass Django; views in `src/apps/files/` enforce organization and per-target RBAC checks (`access.py`) before streaming bytes.

---

## 5. Health Checks & Troubleshooting Playbook

| Symptom | Likely Cause | Diagnostic / Resolution |
|---|---|---|
| `/health/ready/` returns non-200 | PostgreSQL or Redis unreachable from web container | Check Render logs, Supabase pooler URL/credentials, and internal `REDIS_URL`; `/health/live/` verifies app liveness without external I/O. |
| Slow login (`POST /api/v1/auth/token/` or `/accounts/login/` > 2s) | Cross-region DB latency (`ap-south-1`), DB `axes` cleanup scans, or `0.1 vCPU` Beat contention | Verify `DATABASE_URL` targets `ap-southeast-1`, confirm `REDIS_URL` enables `AxesCacheHandler`, keep `CELERY_SLA_MONITOR_SECONDS=180` / `CELERY_OUTBOX_POLL_SECONDS=180`, and keep `ARGON2_MAX_CONCURRENT=2`. |
| Valid credentials fail in UI or API | Case sensitivity, pending membership, inactive user, or Axes lockout | Run interactive check inside container/env: `python manage.py diagnose_login --email <user@domain>` (traces user lookup, `check_password`, Axes key/IP, and `authenticate()`). |
| Invitation or escalation emails time out | Blocked outbound SMTP port (`25`/`465`/`587`) | Switch SMTP port to `2525` or configure `apps.core.email.BrevoAPIEmailBackend` (`EMAIL_TIMEOUT=20`). |
| Uploaded file returns missing on redeploy | S3 env vars unset (`AWS_STORAGE_BUCKET_NAME` empty -> ephemeral container disk) | Configure `AWS_*` env vars on Render pointing to `fieldops-uploads`. |
| Production deploy fails `migrate` or audit trigger check | `RUN_MIGRATIONS_ON_START` running under restricted role or missing trigger | Run `manage.py migrate --noinput` as `fieldops_migrator`; leave web/worker/beat running as `fieldops_app`. |

---

## Related Documentation

- [Deployment & Environments](DEPLOYMENT.md)
- [Architecture Overview](ARCHITECTURE.md)
- [RBAC Permission Matrix](RBAC_MATRIX.md)
- [Handover, Knowledge Transfer & Known Risks](HANDOVER_KT_AND_RISKS.md)
