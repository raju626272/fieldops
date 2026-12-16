# Role-Based Access Control (`apps.rbac`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns the permission catalog autodiscovery engine, per-organization roles, site-scoped role assignments, role templates, and Redis/request-scoped permission bundle caching.

---

## 1. Responsibilities & Core Architecture

* **Autodiscovered Permission Catalog (`catalog.py`, `apps.py`):** Collects all `99` registered permissions declared across app `<app>/permissions.py` modules, supporting one-level permission implication (`expand()`, e.g., `work_order.view` $\rightarrow$ `work_order.view_assigned`, `incident.view` $\rightarrow$ `incident.view_assigned`) and `site_scoped` boundaries.
* **12 System Role Templates (`role_templates.py`):** Defines `owner` (`is_owner=True`) plus `11` departmental and external personas (`admin`, `operations_manager`, `asset_manager`, `maintenance_planner`, `service_dispatcher`, `technician`, `supervisor`, `stores_manager`, `service_manager`, `client_requester`, `auditor`) resolved via `fnmatch` patterns and explicit `excludes`.
* **Additive Template Sync (`services.py`):** `seed_system_roles` and `resync_system_roles` safely add new permissions to system roles without overwriting admin customizations; enforces owner invariants (`assert_not_last_owner`).
* **Short-TTL Permission Caching (`cache.py`, `signals.py`):** Caches membership role keys, effective org/site permission maps, and portal state (`get_membership_rbac_bundle`) with request-local memoization and automatic signal invalidation on `Role`, `RolePermission`, `MembershipRole`, `Membership`, or `PortalAccount` changes.

---

## 2. Models & Schema (`2` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `Permission` | `rbac_permission` | Global synced mirror of registered permission codes |
| `Role` | `rbac_role` | Tenant-owned role definition (`system_key`, `is_owner`, unique name per org) |
| `RolePermission` | `rbac_rolepermission` | Role-to-Permission grant link |
| `MembershipRole` | `rbac_membershiprole` | Assigns a `Role` to a `Membership` (`site=NULL` org-wide or site-restricted) |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/rbac/`):** `catalog.py`, `role_templates.py`, `models.py`, `services.py`, `cache.py`, `signals.py`, `permissions.py`, `views.py`, `api_views.py`, `urls.py`, management command `resync_system_roles`.
* **Templates (`src/templates/rbac/`):** `roles.html`, `role_form.html`.
* **Web UI Routes:** `/app/roles/`, `/app/roles/new/`, `/app/roles/<uuid:pk>/`
* **REST API Routes:** `/api/v1/permissions/`, `/api/v1/roles/`, `/api/v1/roles/{id}/`
* **Registered Permissions (organization-scoped):** `role.view`, `role.manage`.

---

## 4. Verification

```bash
python -m pytest tests/test_rbac.py tests/test_role_scoping.py tests/test_prd_role_and_permission_matrix.py tests/test_role_workflow_gaps.py tests/test_rbac_client_custom_role_regression.py -v
```
Related docs: [RBAC_MATRIX.md](../../../docs/RBAC_MATRIX.md), [AUTH_RBAC_FOUNDATION.md](../../../docs/AUTH_RBAC_FOUNDATION.md).
