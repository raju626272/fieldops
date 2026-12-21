"""System role templates (FieldOps Nexus implementation decision D-005; HPE gives no role names).

Patterns are ``fnmatch`` expressions evaluated against the *registered* permission catalog, so permissions
added by later modules (asset.*, work_order.*, ...) are picked up automatically when roles are re-synced.
Syncing is ADDITIVE: it never removes permissions an organization admin granted or revoked-then-regranted;
it only adds template permissions that did not exist when the role was seeded.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class RoleTemplate:
    key: str
    name: str
    description: str
    patterns: tuple[str, ...] = field(default_factory=tuple)
    is_owner: bool = False
    # codes removed from the wildcard matches (an exact, wildcard-free pattern is never removed): e.g. staff roles with
    # ``*.view`` must not receive the client-portal permissions
    excludes: tuple[str, ...] = field(default_factory=tuple)


# Bump whenever system role templates or permissions change so /health/live/ & migrations track parity
MATRIX_VERSION = "2026.12.21-rbac-v2"


# The 10 Primary System Role Templates as defined by PRD §3.2 (plus top-level Organization Owner)
TEMPLATES: tuple[RoleTemplate, ...] = (
    RoleTemplate("owner", "Organization Owner", "Full control of the organization and all modules.", ("*",), is_owner=True),
    RoleTemplate(
        "admin", "Owner/Superadmin", "System configuration, users, roles, sites, policies, and audit visibility.",
        ("organization.*", "user.*", "role.*", "site.*", "zone.*", "calendar.*", "audit.view", "report.view", "report.create", "qr.*",
         "*.view", "incident.triage", "incident.approve", "work_order.create", "portal.manage"),
        excludes=("portal.request.*",),
    ),
    RoleTemplate(
        "operations_manager", "Operations Manager", "Oversees maintenance and field operations.",
        ("*.view", "incident.*", "work_order.view", "work_order.assign",
         "work_order.dispatch", "maintenance.*", "checklist.*", "inspection.*", "sla.view",
         "sla.acknowledge", "inventory.request", "inventory.reserve", "inventory.reconcile", "contract.check",
         "report.*", "qr.scan"),
        excludes=("portal.request.*",),
    ),
    RoleTemplate(
        "asset_manager", "Asset Manager", "Asset master, hierarchy, status lifecycle, and asset documentation.",
        ("asset.*", "site.view", "zone.view", "zone.create", "zone.update",
         "incident.view", "calendar.view", "maintenance.view", "contract.*", "qr.*", "work_order.view",
         "inventory.view", "inventory.warehouse.view", "inventory.part.view", "report.view"),
    ),
    RoleTemplate(
        "maintenance_planner", "Maintenance Planner", "Maintenance plans, recurrence schedules, job generation, and WO planning.",
        ("asset.view", "asset.history.view", "site.view", "zone.view", "calendar.view", "maintenance.*", "incident.view",
         "work_order.view", "work_order.create", "work_order.plan", "work_order.assign",
         "work_order.dispatch", "work_order.update", "work_order.cancel", "work_order.attach", "checklist.view",
         "checklist.manage", "inspection.view", "inventory.view", "inventory.warehouse.view", "inventory.part.view", "inventory.request",
         "sla.view", "qr.scan"),
    ),
    RoleTemplate(
        "service_dispatcher", "Service Dispatcher", "Assignment, dispatch, rescheduling, route coordination, and escalation.",
        ("asset.view", "asset.category.view", "site.view", "zone.view", "calendar.view", "role.view", "user.view", "audit.view",
         "incident.view", "incident.triage", "incident.approve", "incident.attach",
         "work_order.view", "work_order.create", "work_order.assign", "work_order.dispatch", "work_order.plan",
         "work_order.update", "work_order.attach", "maintenance.view", "contract.view", "checklist.view",
         "inspection.view", "inventory.view", "inventory.warehouse.view", "inventory.part.view",
         "sla.view", "sla.profile.view", "report.view", "qr.scan"),
    ),
    RoleTemplate(
        "technician", "Field Technician", "Assigned jobs, mobile checklist execution, photo evidence, labor time, and parts consumption.",
        ("asset.view", "asset.meter.record", "site.view", "zone.view", "incident.create", "incident.view_assigned",
         "work_order.view_assigned", "work_order.start", "work_order.hold", "work_order.complete", "work_order.record",
         "work_order.attach", "incident.attach", "checklist.execute", "inspection.execute", "inventory.warehouse.view",
         "inventory.request", "inventory.consume", "inventory.part.view", "qr.scan"),
    ),
    RoleTemplate(
        "supervisor", "Supervisor", "Work review, closure approval, exception handling, and operational oversight.",
        ("asset.view", "asset.history.view", "site.view", "zone.view", "incident.*", "work_order.view",
         "work_order.create", "work_order.plan", "work_order.update", "work_order.assign", "work_order.dispatch",
         "work_order.review", "maintenance.view", "work_order.close", "work_order.hold", "work_order.record",
         "work_order.attach", "checklist.*", "inspection.*", "inventory.view", "inventory.warehouse.view", "inventory.part.view",
         "sla.view", "sla.acknowledge", "report.view", "qr.scan"),
        excludes=("inspection.execute", "checklist.execute", "inventory.request"),
    ),
    RoleTemplate(
        "stores_manager", "Stores / Inventory", "Part master, stock balance, reservations, issue/return, and reconciliation.",
        ("inventory.*", "asset.view", "work_order.view", "site.view", "qr.scan"),
        excludes=("inventory.request",),
    ),
    RoleTemplate(
        "service_manager", "Service Manager", "SLA policy, breach review, contract/AMC operations, and dashboard monitoring.",
        ("incident.*", "sla.*", "contract.*", "portal.manage", "work_order.view", "maintenance.view",
         "inventory.view", "inventory.warehouse.view", "inventory.part.view", "asset.view", "site.view", "report.view"),
    ),
    RoleTemplate(
        "client_requester", "Client / Requester", "Raise service request and view restricted status/closure confirmation.",
        ("portal.request.create", "portal.request.view", "portal.request.confirm", "incident.report_owned",
         "incident.view_assigned", "incident.view_owned", "incident.attach", "incident.confirm", "qr.scan"),
    ),
    RoleTemplate(
        "auditor", "Auditor / Compliance", "Read-only asset and service history, audit logs, and compliance evidence.",
        ("*.view", "audit.view", "audit.export", "report.view"),
        excludes=("portal.request.*", "role.view", "user.view", "asset.category.view"),
    ),
)

# Legacy role templates kept for backward-compatibility with existing seedings (not seeded in new orgs)
LEGACY_TEMPLATES: tuple[RoleTemplate, ...] = ()

# Registry dictionary mapping both primary PRD keys and modern aliases
BY_KEY = {t.key: t for t in TEMPLATES + LEGACY_TEMPLATES}

# Aliases for modern PRD naming conventions
BY_KEY["field_technician"] = BY_KEY["technician"]
BY_KEY["stores_inventory"] = BY_KEY["stores_manager"]
BY_KEY["compliance"] = BY_KEY["auditor"]

# Primary role keys recognized across organization UI, invitation, and role management
PRIMARY_ROLE_KEYS: tuple[str, ...] = tuple(t.key for t in TEMPLATES) + (
    "field_technician",
    "stores_inventory",
    "compliance",
)
