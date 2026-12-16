"""UI utilities and role/persona detectors."""
from __future__ import annotations

import uuid

TECHNICIAN_ROLE_KEYS = ("technician", "field_technician")


def _is_db_membership(membership) -> bool:
    return bool(
        membership is not None
        and isinstance(getattr(membership, "pk", None), uuid.UUID | int)
        and isinstance(getattr(membership, "organization_id", None), uuid.UUID | int)
    )


def is_technician_membership(membership) -> bool:
    """Return True when the membership holds a technician role or technician-scoped work order permissions."""
    if not _is_db_membership(membership):
        return False
    try:
        from apps.rbac import cache as rbac_cache
        from apps.rbac import services as rbac

        bundle = rbac_cache.get_membership_rbac_bundle(membership)
        if bundle["role_keys"] & set(TECHNICIAN_ROLE_KEYS):
            return True
        return bool(
            not rbac.has_permission_anywhere(membership, "work_order.view")
            and rbac.has_permission_anywhere(membership, "work_order.view_assigned")
        )
    except Exception:
        return False


def is_client_membership(membership) -> bool:
    """Returns True if the membership belongs to a client/requester portal persona.

    Checks:
    1. Active PortalAccount in the organization.
    2. Any enabled PortalAccount record for this membership.
    3. Assigned `client_requester` RBAC role.
    4. Demo/Persona email convention (client.requester@...).
    5. Pure client-only portal permissions.
    """
    if membership is None:
        return False

    staff_roles = {
        "owner", "admin", "service_dispatcher", "operations_manager", "asset_manager",
        "maintenance_planner", "supervisor", "stores_manager", "stores_inventory",
        "service_manager", "auditor", "compliance", *TECHNICIAN_ROLE_KEYS,
    }
    client_allowed = {
        "incident.report_owned",
        "incident.view_owned",
        "incident.view_assigned",
        "incident.attach",
        "incident.confirm",
        "qr.scan",
        "user.self",
    }

    if not _is_db_membership(membership):
        return False

    try:
        from apps.rbac import cache as rbac_cache

        bundle = rbac_cache.get_membership_rbac_bundle(membership)
        role_keys = bundle["role_keys"]
        if role_keys & staff_roles:
            return False
        assigned_codes = bundle["raw_org_codes"] | bundle["all_site_codes"]
        if any(not p.startswith("portal.request.") and p not in client_allowed for p in assigned_codes):
            return False
        if bundle["portal_enabled"]:
            return True
        if "portal_account" in getattr(getattr(membership, "_state", None), "fields_cache", {}):
            pa = membership.portal_account
            if pa is not None and getattr(pa, "is_enabled", False) is True:
                return True
        if "client_requester" in role_keys:
            return True
        user = getattr(membership, "user", None)
        email = getattr(user, "email", "")
        if isinstance(email, str) and email and any(
            email.lower().startswith(pfx) for pfx in ("client.requester@", "client.", "customer.portal@")
        ):
            return True
        perms = bundle["org_codes"]
        if perms and all(p.startswith("portal.request.") or p in client_allowed for p in perms):
            return True
    except Exception:
        return False

    return False
