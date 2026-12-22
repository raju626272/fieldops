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


_STAFF_ROLES = frozenset({
    "owner", "admin", "service_dispatcher", "operations_manager", "asset_manager",
    "maintenance_planner", "supervisor", "stores_manager", "stores_inventory",
    "service_manager", "auditor", "compliance", *TECHNICIAN_ROLE_KEYS,
})
_CLIENT_ALLOWED_PERMS = frozenset({
    "incident.report_owned",
    "incident.view_owned",
    "incident.view_assigned",
    "incident.attach",
    "incident.confirm",
    "qr.scan",
    "user.self",
})
_CLIENT_EMAIL_PREFIXES = ("client.requester@", "client.", "customer.portal@")


def _is_client_allowed_perm(code: str) -> bool:
    return code.startswith("portal.request.") or code in _CLIENT_ALLOWED_PERMS


def _has_cached_enabled_portal_account(membership) -> bool:
    fields_cache = getattr(getattr(membership, "_state", None), "fields_cache", {})
    if "portal_account" not in fields_cache:
        return False
    pa = membership.portal_account
    return pa is not None and getattr(pa, "is_enabled", False) is True


def _has_client_email_prefix(membership) -> bool:
    user = getattr(membership, "user", None)
    email = getattr(user, "email", "")
    if not isinstance(email, str) or not email:
        return False
    lower_email = email.lower()
    return any(lower_email.startswith(pfx) for pfx in _CLIENT_EMAIL_PREFIXES)


def is_client_membership(membership) -> bool:
    """Returns True if the membership belongs to a client/requester portal persona.

    Checks:
    1. Active PortalAccount in the organization.
    2. Any enabled PortalAccount record for this membership.
    3. Assigned `client_requester` RBAC role.
    4. Demo/Persona email convention (client.requester@...).
    5. Pure client-only portal permissions.
    """
    if not _is_db_membership(membership):
        return False

    try:
        from apps.rbac import cache as rbac_cache

        bundle = rbac_cache.get_membership_rbac_bundle(membership)
        role_keys = bundle["role_keys"]
        if role_keys & _STAFF_ROLES:
            return False
        assigned_codes = bundle["raw_org_codes"] | bundle["all_site_codes"]
        if any(not _is_client_allowed_perm(p) for p in assigned_codes):
            return False
        if (
            bundle["portal_enabled"]
            or _has_cached_enabled_portal_account(membership)
            or "client_requester" in role_keys
            or _has_client_email_prefix(membership)
        ):
            return True
        perms = bundle["org_codes"]
        return bool(perms and all(_is_client_allowed_perm(p) for p in perms))
    except Exception:
        return False
