# FieldOps Nexus — RBAC Permission Matrix

Comprehensive reference of FieldOps Nexus's tenant-isolated, site-scoped Role-Based Access Control model, enforcement layers, implication graph, and full **12 System Roles × 99 Permissions** matrix extracted directly from `src/apps/rbac/catalog.py`, `src/apps/rbac/role_templates.py`, and module `permissions.py` registrations. For architectural proof and policy decisions (`D-0NN`), see [AUTH_RBAC_FOUNDATION.md](AUTH_RBAC_FOUNDATION.md) and [../src/apps/rbac/README.md](../src/apps/rbac/README.md).

---

## 1. Access Control Model & Enforcement Layers

1. **Identity & Tenant Boundary:** Accounts (`apps.accounts.User`) hold zero business permissions directly; access requires an `ACTIVE` `tenancy.Membership` for the requested `Organization` resolved by `TenantContextMiddleware` (UI sessions) or `TenantAPIMixin` (JWT/`X-Organization` API requests).
2. **Site Scoping (`MembershipRole`):**
   - `site=NULL` grants the role's permissions across **all** sites in the organization.
   - `site=<id>` restricts **Site-scoped** (`90` codes) checks to records associated with that site; **Org-wide** (`9` codes: `organization.*`, `user.*`, `role.*`, `site.create`) apply across the organization.
3. **Owner & Implication Expansion:**
   - `Role.is_owner=True` (`owner` template) implicitly satisfies every registered permission code (`99 / 99`).
   - Implication graph (`implies` in `src/apps/rbac/catalog.py`):
     - `incident.view` implies `incident.view_assigned`
     - `work_order.view` implies `work_order.view_assigned`
4. **Server-Side Enforcement Chain:**
   - **ORM Isolation:** `TenantManager` (`src/apps/core/tenant.py`) fails closed unless an active tenant context is set.
   - **UI Views:** `TenantPermissionMixin` (`src/apps/ui/mixins.py`) checks `rbac.services.has_permission(membership, code, site)`.
   - **DRF Endpoints:** `TenantAPIMixin` + `HasOrgPermission` / `MEMBER_ONLY` (`src/apps/tenancy/api.py`) plus viewset `permission_map` and object/service guards via `require_permission()` (`src/apps/core/apiutils.py`).
   - **Attachments:** Per-target download authorization in `src/apps/files/access.py`.
   - **Caching:** Short-TTL Redis membership/permission cache in `src/apps/rbac/cache.py` with immediate invalidation on role, permission, or membership changes.

---

## 2. System Role Templates (`12` Roles)

Resynchronized across existing organizations via `python manage.py resync_system_roles` ([OPERATIONS_ADMIN_GUIDE.md](OPERATIONS_ADMIN_GUIDE.md)).

| Role Key | Display Name | Owner Flag | Direct Perms | Effective Perms | Operational Scope |
|---|---|---:|---:|---:|---|
| `owner` | Organization Owner | Yes | 99 | 99 | Full control of the organization and all modules. |
| `admin` | Owner/Superadmin | No | 42 | 44 | System configuration, users, roles, sites, policies, and audit visibility. |
| `operations_manager` | Operations Manager | No | 47 | 48 | Oversees maintenance and field operations. |
| `asset_manager` | Asset Manager | No | 29 | 31 | Asset master, hierarchy, status lifecycle, and asset documentation. |
| `maintenance_planner` | Maintenance Planner | No | 29 | 31 | Maintenance plans, recurrence schedules, job generation, and WO planning. |
| `service_dispatcher` | Service Dispatcher | No | 24 | 26 | Assignment, dispatch, rescheduling, route coordination, and escalation. |
| `technician` | Field Technician | No | 19 | 19 | Assigned jobs, mobile checklist execution, photo evidence, labor time, and parts consumption. |
| `supervisor` | Supervisor | No | 38 | 39 | Work review, closure approval, exception handling, and operational oversight. |
| `stores_manager` | Stores / Inventory | No | 17 | 18 | Part master, stock balance, reservations, issue/return, and reconciliation. |
| `service_manager` | Service Manager | No | 28 | 29 | SLA policy, breach review, contract/AMC operations, and dashboard monitoring. |
| `client_requester` | Client / Requester | No | 9 | 9 | Raise service request and view restricted status/closure confirmation. |
| `auditor` | Auditor / Compliance | No | 21 | 23 | Read-only asset and service history, audit logs, and compliance evidence. |

---

## 3. Complete Permission Matrix (`99` Codes across `19` Resource Groups)

**Legend:** `D` = Directly granted by role template | `I` = Granted transitively via `implies` rule | `—` = Not granted

| Permission Code | Module | Scope | Implies | `owner` | `admin` | `operations_manager` | `asset_manager` | `maintenance_planner` | `service_dispatcher` | `technician` | `supervisor` | `stores_manager` | `service_manager` | `client_requester` | `auditor` |
|---|---|---|---|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|:---:|
| `asset.category.manage` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.change_status` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.create` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.document.manage` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.hierarchy.manage` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.history.view` | asset | Site | — | **D** | **D** | **D** | **D** | **D** | — | — | **D** | — | — | — | **D** |
| `asset.meter.record` | asset | Site | — | **D** | — | — | **D** | — | — | **D** | — | — | — | — | — |
| `asset.update` | asset | Site | — | **D** | — | — | **D** | — | — | — | — | — | — | — | — |
| `asset.view` | asset | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** |
| `audit.export` | audit | Site | — | **D** | — | — | — | — | — | — | — | — | — | — | **D** |
| `audit.view` | audit | Site | — | **D** | **D** | **D** | — | — | — | — | — | — | — | — | **D** |
| `calendar.create` | calendar | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `calendar.delete` | calendar | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `calendar.update` | calendar | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `calendar.view` | calendar | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | — | — | — | — | **D** |
| `checklist.execute` | checklist | Site | — | **D** | — | **D** | — | — | — | **D** | — | — | — | — | — |
| `checklist.manage` | checklist | Site | — | **D** | — | **D** | — | **D** | — | — | **D** | — | — | — | — |
| `checklist.view` | checklist | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | — | — | — | **D** |
| `contract.check` | contracts | Site | — | **D** | — | **D** | **D** | **D** | — | — | — | — | **D** | — | — |
| `contract.create` | contracts | Site | — | **D** | — | — | **D** | — | — | — | — | — | **D** | — | — |
| `contract.update` | contracts | Site | — | **D** | — | — | **D** | — | — | — | — | — | **D** | — | — |
| `contract.view` | contracts | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | — | — | **D** | — | **D** |
| `report.create` | dashboards | Site | — | **D** | **D** | **D** | — | — | — | — | — | — | — | — | — |
| `report.view` | dashboards | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | **D** | **D** | — | **D** |
| `incident.approve` | incident | Site | — | **D** | **D** | **D** | — | — | **D** | — | **D** | — | **D** | — | — |
| `incident.attach` | incident | Site | — | **D** | — | **D** | — | — | **D** | **D** | **D** | — | **D** | **D** | — |
| `incident.close` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | — | — |
| `incident.confirm` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | **D** | — |
| `incident.create` | incident | Site | — | **D** | — | **D** | — | — | — | **D** | **D** | — | **D** | — | — |
| `incident.downtime.manage` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | — | — |
| `incident.report_owned` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | **D** | — |
| `incident.triage` | incident | Site | — | **D** | **D** | **D** | — | — | **D** | — | **D** | — | **D** | — | — |
| `incident.update` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | — | — |
| `incident.view` | incident | Site | `incident.view_assigned` | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | — | **D** | — | **D** |
| `incident.view_assigned` | incident | Site | — | **D** | *I* | **D** | *I* | *I* | *I* | **D** | **D** | — | **D** | **D** | *I* |
| `incident.view_owned` | incident | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | **D** | — |
| `inspection.execute` | inspection | Site | — | **D** | — | **D** | — | — | — | **D** | — | — | — | — | — |
| `inspection.review` | inspection | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | — | — | — |
| `inspection.view` | inspection | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | — | — | — | **D** |
| `inventory.adjust` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.consume` | inventory | Site | — | **D** | — | — | — | — | — | **D** | — | **D** | — | — | — |
| `inventory.issue` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.part.manage` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.part.view` | inventory | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** |
| `inventory.receive` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.reconcile` | inventory | Site | — | **D** | — | **D** | — | — | — | — | — | **D** | — | — | — |
| `inventory.request` | inventory | Site | — | **D** | — | **D** | — | **D** | — | **D** | — | — | — | — | — |
| `inventory.reserve` | inventory | Site | — | **D** | — | **D** | — | — | — | — | — | **D** | — | — | — |
| `inventory.return` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.transfer` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `inventory.view` | inventory | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | **D** | **D** | — | **D** |
| `inventory.warehouse.manage` | inventory | Site | — | **D** | — | — | — | — | — | — | — | **D** | — | — | — |
| `maintenance.create` | maintenance | Site | — | **D** | — | **D** | — | **D** | — | — | — | — | — | — | — |
| `maintenance.generate` | maintenance | Site | — | **D** | — | **D** | — | **D** | — | — | — | — | — | — | — |
| `maintenance.update` | maintenance | Site | — | **D** | — | **D** | — | **D** | — | — | — | — | — | — | — |
| `maintenance.view` | maintenance | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | — | **D** | — | **D** |
| `organization.update` | organization | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `organization.view` | organization | Org | — | **D** | **D** | **D** | — | — | — | — | — | — | — | — | **D** |
| `portal.manage` | portal | Site | — | **D** | **D** | — | — | — | — | — | — | — | **D** | — | — |
| `portal.request.confirm` | portal | Site | — | **D** | — | — | — | — | — | — | — | — | — | **D** | — |
| `portal.request.create` | portal | Site | — | **D** | — | — | — | — | — | — | — | — | — | **D** | — |
| `portal.request.view` | portal | Site | — | **D** | — | — | — | — | — | — | — | — | — | **D** | — |
| `qr.generate` | qr | Site | — | **D** | **D** | — | **D** | — | — | — | — | — | — | — | — |
| `qr.scan` | qr | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | — |
| `qr.view` | qr | Site | — | **D** | **D** | **D** | **D** | — | — | — | — | — | — | — | **D** |
| `role.manage` | role | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `role.view` | role | Org | — | **D** | **D** | **D** | — | — | — | — | — | — | — | — | **D** |
| `site.contact.manage` | site | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `site.create` | site | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `site.deactivate` | site | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `site.update` | site | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `site.view` | site | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** |
| `sla.acknowledge` | sla | Site | — | **D** | — | **D** | — | — | — | — | **D** | — | **D** | — | — |
| `sla.manage` | sla | Site | — | **D** | — | — | — | — | — | — | — | — | **D** | — | — |
| `sla.process` | sla | Site | — | **D** | — | — | — | — | — | — | — | — | **D** | — | — |
| `sla.view` | sla | Site | — | **D** | **D** | **D** | — | **D** | **D** | — | **D** | — | **D** | — | **D** |
| `user.deactivate` | user | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `user.invite` | user | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `user.update` | user | Org | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `user.view` | user | Org | — | **D** | **D** | **D** | — | — | — | — | — | — | — | — | **D** |
| `work_order.assign` | work_order | Site | — | **D** | — | **D** | — | **D** | **D** | — | **D** | — | — | — | — |
| `work_order.attach` | work_order | Site | — | **D** | — | — | — | **D** | **D** | **D** | **D** | — | — | — | — |
| `work_order.cancel` | work_order | Site | — | **D** | — | — | — | **D** | — | — | — | — | — | — | — |
| `work_order.close` | work_order | Site | — | **D** | — | — | — | — | — | — | **D** | — | — | — | — |
| `work_order.complete` | work_order | Site | — | **D** | — | — | — | — | — | **D** | — | — | — | — | — |
| `work_order.create` | work_order | Site | — | **D** | **D** | — | — | **D** | **D** | — | **D** | — | — | — | — |
| `work_order.dispatch` | work_order | Site | — | **D** | — | **D** | — | **D** | **D** | — | **D** | — | — | — | — |
| `work_order.hold` | work_order | Site | — | **D** | — | — | — | — | — | **D** | **D** | — | — | — | — |
| `work_order.plan` | work_order | Site | — | **D** | — | — | — | **D** | **D** | — | **D** | — | — | — | — |
| `work_order.record` | work_order | Site | — | **D** | — | — | — | — | — | **D** | **D** | — | — | — | — |
| `work_order.review` | work_order | Site | — | **D** | — | — | — | — | — | — | **D** | — | — | — | — |
| `work_order.start` | work_order | Site | — | **D** | — | — | — | — | — | **D** | — | — | — | — | — |
| `work_order.update` | work_order | Site | — | **D** | — | — | — | **D** | **D** | — | **D** | — | — | — | — |
| `work_order.view` | work_order | Site | `work_order.view_assigned` | **D** | **D** | **D** | **D** | **D** | **D** | — | **D** | **D** | **D** | — | **D** |
| `work_order.view_assigned` | work_order | Site | — | **D** | *I* | *I* | *I* | *I* | *I* | **D** | *I* | *I* | *I* | — | *I* |
| `zone.create` | zone | Site | — | **D** | **D** | — | **D** | — | — | — | — | — | — | — | — |
| `zone.deactivate` | zone | Site | — | **D** | **D** | — | — | — | — | — | — | — | — | — | — |
| `zone.update` | zone | Site | — | **D** | **D** | — | **D** | — | — | — | — | — | — | — | — |
| `zone.view` | zone | Site | — | **D** | **D** | **D** | **D** | **D** | **D** | **D** | **D** | — | — | — | **D** |
