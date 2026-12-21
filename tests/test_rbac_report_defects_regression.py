"""Regression tests for verified RBAC defects in FieldOps_Nexus_RBAC_Testing_Report.xlsx."""
import pytest

from apps.notifications.models import Notification
from apps.portal.models import PortalAccount
from apps.sla.models import SLAProfile

pytestmark = [pytest.mark.django_db, pytest.mark.rbac]


def _make_portal_client(make_member, org, email="client.rbac@acme.test"):
    m = make_member(org, email, "client_requester")
    PortalAccount.objects.get_or_create(
        organization=org,
        membership=m,
        defaults={"company_name": "Acme Corp", "is_enabled": True},
    )
    return m


# ---------------------------------------------------------------------------
# R1: Asset Categories (/app/assets/categories/) — RBAC-098..103
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "role_key",
    [
        "maintenance_planner",
        "supervisor",
        "technician",
        "stores_manager",
        "service_manager",
        "auditor",
        "service_dispatcher",
    ],
)
def test_asset_categories_ui_denied_without_manage_permission(client, org_a, make_member, role_key):
    """Roles lacking asset.category.manage must receive 403 on GET /app/assets/categories/."""
    m = make_member(org_a, f"{role_key}.cat@alpha.test", role_key)
    client.force_login(m.user)
    resp = client.get("/app/assets/categories/")
    assert resp.status_code == 403


def test_asset_categories_ui_allowed_for_managers_and_api_dropdown_for_viewers(
    client, as_user, org_a, owner_a, make_member
):
    """asset.category.manage roles access /app/assets/categories/; asset.view roles still read API."""
    client.force_login(owner_a)
    assert client.get("/app/assets/categories/").status_code == 200

    asset_mgr = make_member(org_a, "am.cat@alpha.test", "asset_manager")
    client.force_login(asset_mgr.user)
    assert client.get("/app/assets/categories/").status_code == 200

    # Dropdown lookup via API remains available to roles with asset.view
    planner = make_member(org_a, "planner.catapi@alpha.test", "maintenance_planner")
    api = as_user(planner.user, org_a)
    assert api.get("/api/v1/asset-categories/").status_code == 200


# ---------------------------------------------------------------------------
# R2: SLA Profiles (/app/sla/profiles/) — RBAC-173, 180, 437, 444
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("role_key", ["auditor", "service_dispatcher"])
def test_sla_profiles_read_only_access_for_sla_view_roles(client, org_a, make_member, role_key):
    """Roles with sla.view (Auditor, Service Dispatcher) can view SLA profiles without mutation UI/actions."""
    profile = SLAProfile.objects.create(
        organization=org_a,
        name="Critical Breakdown View Check",
        applies_to=SLAProfile.AppliesTo.REQUEST,
        is_active=True,
    )
    m = make_member(org_a, f"{role_key}.sla@alpha.test", role_key)
    client.force_login(m.user)

    list_resp = client.get("/app/sla/profiles/")
    assert list_resp.status_code == 200
    list_html = list_resp.content.decode()
    assert 'id="btn-create-profile"' not in list_html
    assert f"/app/sla/profiles/{profile.pk}/edit/" not in list_html

    detail_resp = client.get(f"/app/sla/profiles/{profile.pk}/")
    assert detail_resp.status_code == 200
    detail_html = detail_resp.content.decode()
    assert f"/app/sla/profiles/{profile.pk}/edit/" not in detail_html
    assert f"/app/sla/profiles/{profile.pk}/active/" not in detail_html
    assert 'id="btn_open_target_add"' not in detail_html
    assert 'id="btn_open_rule_add"' not in detail_html

    # Write endpoints must still be strictly denied (403)
    assert client.get("/app/sla/profiles/new/").status_code == 403
    assert client.post("/app/sla/profiles/new/", {"name": "Injected"}).status_code == 403
    assert client.post(f"/app/sla/profiles/{profile.pk}/edit/", {"name": "Hijacked"}).status_code == 403
    assert client.post(f"/app/sla/profiles/{profile.pk}/active/", {"active": "0"}).status_code == 403
    assert client.post(f"/app/sla/profiles/{profile.pk}/targets/", {}).status_code == 403
    assert client.post(f"/app/sla/profiles/{profile.pk}/rules/", {}).status_code == 403


def test_sla_profiles_manage_controls_visible_for_service_manager_and_denied_without_sla_view(
    client, org_a, make_member
):
    """Service Manager sees SLA management controls; non-SLA roles get 403 on list/detail."""
    profile = SLAProfile.objects.create(
        organization=org_a,
        name="Standard Response SLA",
        applies_to=SLAProfile.AppliesTo.REQUEST,
        is_active=True,
    )
    svc_mgr = make_member(org_a, "svc.mgr.sla@alpha.test", "service_manager")
    client.force_login(svc_mgr.user)
    list_html = client.get("/app/sla/profiles/").content.decode()
    assert 'id="btn-create-profile"' in list_html
    detail_html = client.get(f"/app/sla/profiles/{profile.pk}/").content.decode()
    assert f"/app/sla/profiles/{profile.pk}/edit/" in detail_html

    for ro_role in ("maintenance_planner", "supervisor"):
        m = make_member(org_a, f"{ro_role}.rosla@alpha.test", ro_role)
        client.force_login(m.user)
        ro_resp = client.get("/app/sla/profiles/")
        assert ro_resp.status_code == 200
        assert 'id="btn-create-profile"' not in ro_resp.content.decode()
        assert client.post("/app/sla/profiles/new/", {"name": "Blocked"}).status_code == 403

    for denied_role in ("asset_manager", "technician", "stores_manager"):
        m = make_member(org_a, f"{denied_role}.nosla@alpha.test", denied_role)
        client.force_login(m.user)
        assert client.get("/app/sla/profiles/").status_code == 403


# ---------------------------------------------------------------------------
# R3: Notifications UI (/app/notifications/) — RBAC-225
# ---------------------------------------------------------------------------


def test_notifications_ui_blocked_for_client_requester_while_portal_bell_works(client, org_a, make_member):
    """Client / Requester cannot open internal /app/notifications/, while portal bell/read still work."""
    cm = _make_portal_client(make_member, org_a, "client.notif@acme.test")
    n = Notification.objects.create(
        organization=org_a,
        recipient=cm.user,
        title="Portal update",
        body="Technician scheduled.",
        link="",
    )

    client.force_login(cm.user)
    assert client.get("/app/notifications/").status_code == 403

    # Portal dashboard still loads without linking client to internal /app/notifications/
    portal_html = client.get("/app/portal/").content.decode()
    assert 'href="/app/notifications/"' not in portal_html

    # Portal topbar HTMX bell still works without showing "View all" -> /app/notifications/
    bell_resp = client.get("/app/notifications/bell/")
    assert bell_resp.status_code == 200
    bell_html = bell_resp.content.decode()
    assert 'href="/app/notifications/"' not in bell_html
    assert "View all" not in bell_html

    # Marking notification read with empty link redirects inside portal, not /app/notifications/
    read_resp = client.post(f"/app/notifications/{n.pk}/read/")
    assert read_resp.status_code == 302
    assert read_resp.url.startswith("/app/portal/")

    # Marking all read redirects inside portal, not /app/notifications/
    read_all_resp = client.post("/app/notifications/read-all/")
    assert read_all_resp.status_code == 302
    assert read_all_resp.url.startswith("/app/portal/")

    # Internal staff still access /app/notifications/ cleanly
    tech = make_member(org_a, "tech.notif@alpha.test", "technician")
    client.force_login(tech.user)
    assert client.get("/app/notifications/").status_code == 200


# ---------------------------------------------------------------------------
# R4: Internal /app/incidents/ UI blocked for Client / Requester — RBAC-412
# ---------------------------------------------------------------------------


def test_client_requester_blocked_from_internal_incidents_ui_but_uses_portal(
    client, as_user, org_a, make_member
):
    """Client / Requester must receive 403 on internal /app/incidents/ UI and continue using /app/portal/."""
    cm = _make_portal_client(make_member, org_a, "client.inc@acme.test")
    client.force_login(cm.user)

    assert client.get("/app/incidents/").status_code == 403
    assert client.get("/app/incidents/new/").status_code == 403

    # Self-service portal remains accessible
    assert client.get("/app/portal/").status_code == 200
    assert client.get("/app/portal/requests/").status_code == 200
    assert client.get("/app/portal/requests/new/").status_code == 200

    # Portal API works for clients while internal incidents API stays denied (403)
    api = as_user(cm.user, org_a)
    assert api.get("/api/v1/portal/requests/").status_code == 200
    assert api.get("/api/v1/incidents/").status_code == 403

    # Internal staff still access /app/incidents/ cleanly
    tech = make_member(org_a, "tech.inc@alpha.test", "technician")
    client.force_login(tech.user)
    assert client.get("/app/incidents/").status_code == 200


# ---------------------------------------------------------------------------
# R5: Notifications API client isolation (RBAC-368) & cross-module view grants
#     (RBAC-129, 130, 135, 146, 157, 322, 333, 371, 372, 377, 448)
# ---------------------------------------------------------------------------


def test_notifications_api_blocked_for_client_requester_list_and_retrieve(
    as_user, org_a, make_member
):
    """RBAC-368: Client / Requester must receive 403 on internal notification list/detail APIs."""
    cm = _make_portal_client(make_member, org_a, "client.notifapi@acme.test")
    n = Notification.objects.create(
        organization=org_a,
        recipient=cm.user,
        title="Portal update",
        body="Technician scheduled.",
        link="",
    )

    api = as_user(cm.user, org_a)
    assert api.get("/api/v1/notifications/").status_code == 403
    assert api.get(f"/api/v1/notifications/{n.pk}/").status_code == 403

    # Internal staff members still read their notifications normally
    tech = make_member(org_a, "tech.notifapi@alpha.test", "technician")
    assert as_user(tech.user, org_a).get("/api/v1/notifications/").status_code == 200


@pytest.mark.parametrize(
    ("role_key", "allowed_ui_urls", "allowed_api_urls", "denied_write_urls"),
    [
        (
            "asset_manager",
            ["/app/maintenance/plans/"],
            ["/api/v1/maintenance-plans/"],
            ["/app/maintenance/plans/new/"],
        ),
        (
            "service_dispatcher",
            ["/app/maintenance/plans/", "/app/contracts/agreements/"],
            ["/api/v1/maintenance-plans/", "/api/v1/agreements/"],
            ["/app/maintenance/plans/new/", "/app/contracts/agreements/new/"],
        ),
        (
            "service_manager",
            [
                "/app/maintenance/plans/",
                "/app/inventory/parts/",
                "/app/inventory/warehouses/",
            ],
            [
                "/api/v1/maintenance-plans/",
                "/api/v1/parts/",
                "/api/v1/warehouses/",
            ],
            [
                "/app/maintenance/plans/new/",
                "/app/inventory/parts/new/",
                "/app/inventory/warehouses/new/",
            ],
        ),
    ],
)
def test_operational_roles_read_cross_module_views_without_write_escalation(
    client, as_user, org_a, make_member, role_key, allowed_ui_urls, allowed_api_urls, denied_write_urls
):
    """Cross-module read permissions allow list/API viewing while write endpoints remain 403."""
    m = make_member(org_a, f"{role_key}.retest@alpha.test", role_key)
    client.force_login(m.user)
    api = as_user(m.user, org_a)

    for url in allowed_ui_urls:
        assert client.get(url).status_code == 200, url
    for url in allowed_api_urls:
        assert api.get(url).status_code == 200, url
    for url in denied_write_urls:
        assert client.get(url).status_code == 403, url


def test_seed_system_roles_additively_syncs_existing_organization(org_a):
    """Additive resync restores missing template permissions (e.g. after deploy) and invalidates cache."""
    from apps.rbac import services as rbac_services
    from apps.rbac.models import Role, RolePermission

    svc_role = Role.objects.unscoped().get(organization=org_a, system_key="service_manager")
    RolePermission.objects.filter(
        role=svc_role,
        permission__code__in=("maintenance.view", "inventory.view", "inventory.part.view"),
    ).delete()

    rbac_services.seed_system_roles(org_a, prune_extra=False)

    synced_codes = set(
        RolePermission.objects.filter(role=svc_role).values_list("permission__code", flat=True)
    )
    assert {"maintenance.view", "inventory.view", "inventory.part.view"} <= synced_codes
