# Multi-Tenancy & Platform Organizations (`apps.tenancy`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns tenant organizations, organization memberships (`INVITED`, `ACTIVE`, `SUSPENDED`), tenant request context resolution, and Platform Super Admin management.

---

## 1. Responsibilities & Core Architecture

* **Tenant Isolation Pipeline (`middleware.py`, `api.py`):** `TenantContextMiddleware` resolves active organization context from session (for HTML views) or activates `PLATFORM` mode on `/platform/` routes for `is_platform_admin` users. `TenantAPIMixin` and `HasOrgPermission` enforce API tenant resolution (`X-Organization` header), persona isolation (restricting `client_requester` accounts to `/api/v1/portal/`, `/api/v1/client/`, and `/api/v1/portal-accounts/`), and endpoint `permission_map` checks.
* **Membership Lifecycle (`services.py`):** Invitation (`invite_member`, `resend_invitation`), role assignment (`add_role_assignment`, `remove_role_assignment`), activation/suspension (`set_member_active`), and owner-protection invariants.
* **Platform Governance (`platform_views.py`, `tasks.py`):** Create/activate/suspend organizations, schedule or cancel deletion (`schedule_organization_deletion`, `process_due_scheduled_deletions` Celery Beat hourly task), and safely purge deleted organization data via `psycopg.sql.Identifier` table quoting (`permanently_delete_organization`).

---

## 2. Models & Schema (`2` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `Organization` | `tenancy_organization` | Tenant root (`name`, `slug`, `status`, timezone, scheduled deletion metadata) |
| `Membership` | `tenancy_membership` | Unique `(user, organization)` link (`INVITED`, `ACTIVE`, `SUSPENDED`, job metadata) |

---

## 3. Package Layout & Services

* **Source (`src/apps/tenancy/`):** `models.py`, `middleware.py`, `api.py`, `api_views.py`, `platform_views.py`, `platform_urls.py`, `views.py`, `urls.py`, `selectors.py`, `services.py`, `forms.py`, `tasks.py`.
* **Templates (`src/templates/tenancy/`):** `organization.html`, `members.html`, `member_detail.html`, `member_invite.html`, `platform_overview.html`, `platform_organizations.html`, `platform_organization_create.html`, `platform_audit.html`.

---

## 4. Endpoints & RBAC

* **Tenant UI Routes:** `/app/organization/`, `/app/users/`, `/app/users/invite/`, `/app/users/<uuid:pk>/`
* **Platform Admin UI Routes:** `/platform/overview/`, `/platform/organizations/`, `/platform/organizations/new/`, `/platform/organizations/<uuid:org_id>/{status,delete,delete-now,cancel-deletion,owner-credentials}/`, `/platform/audit/`
* **REST API Routes:** `/api/v1/organization/`, `/api/v1/members/` (alias `/api/v1/users/`), `/api/v1/platform/organizations/`, `/api/v1/platform/users/`
* **Registered Permissions (organization-scoped):** `organization.view`, `organization.update`, `user.view`, `user.invite`, `user.update`, `user.deactivate`. Platform endpoints require `is_platform_admin=True`.

---

## 5. Verification

```bash
python -m pytest tests/test_tenant_isolation.py tests/test_platform_admin_organizations.py tests/test_organization_deletion_scheduling.py -v
```
Related docs: [AUTH_RBAC_FOUNDATION.md](../../../docs/AUTH_RBAC_FOUNDATION.md), [RBAC_MATRIX.md](../../../docs/RBAC_MATRIX.md), [DOMAIN_MODEL.md](../../../docs/DOMAIN_MODEL.md).
