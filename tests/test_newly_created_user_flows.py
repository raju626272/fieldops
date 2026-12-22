"""End-to-end regression tests for newly created users across UI, API, and Platform Admin flows."""
from __future__ import annotations

import re
from datetime import timedelta

import pytest
from django.core import mail
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.checklists import services as checklist_services
from apps.incidents import selectors as incident_selectors
from apps.portal import services as portal_services
from apps.portal.models import PortalAccount, PortalAssetGrant
from apps.rbac import services as rbac
from apps.tenancy import services as tenancy
from apps.tenancy.models import Membership
from apps.workorders import services as wo_services
from apps.workorders.assignment_rules import available_technicians
from apps.workspace import services as workspace_services
from apps.workspace.models import TechnicianProfile as WorkspaceTechProfile

pytestmark = pytest.mark.django_db

PASSWORD = "FieldOps@2026!"

ALL_WORKFLOW_ROLES = (
    "admin",
    "asset_manager",
    "maintenance_planner",
    "service_dispatcher",
    "technician",
    "supervisor",
    "stores_manager",
    "service_manager",
    "client_requester",
    "auditor",
)


def _ui_invite(client, actor, org, *, email: str, full_name: str, role_key: str, site=None, all_sites: bool = False, password: str | None = PASSWORD):
    client.force_login(actor)
    role = rbac.system_role_by_key(org, role_key)
    payload = {
        "email": email,
        "full_name": full_name,
        "roles": [str(role.pk)],
    }
    if password is not None:
        payload["password"] = password
    if all_sites:
        payload["all_sites"] = "on"
    elif site is not None:
        payload["sites"] = [str(site.pk)]
    resp = client.post("/app/users/invite/", payload)
    assert resp.status_code == 302, f"UI invite for {role_key} returned {resp.status_code}"
    user = User.objects.get(email=email.lower())
    membership = Membership.objects.unscoped().get(user=user, organization=org)
    return user, membership


def test_ui_created_users_all_roles_can_login_and_open_every_sidebar_link(client, org_a, owner_a, site_a1, make_asset):
    """Every newly created user role via /app/users/invite/ signs in cleanly and loads every sidebar route without 403/500."""
    make_asset(org_a, site_a1, "UI-NAV-PUMP-01")

    for idx, role_key in enumerate(ALL_WORKFLOW_ROLES):
        email = f"ui.nav.{role_key}@alpha.test"
        _ui_invite(
            client,
            owner_a,
            org_a,
            email=email,
            full_name=f"Nav {role_key.replace('_', ' ').title()}",
            role_key=role_key,
            site=site_a1,
            all_sites=(role_key == "admin"),
        )
        client.logout()
        login_res = client.post(
            "/accounts/login/",
            {"username": email, "password": PASSWORD},
            REMOTE_ADDR=f"10.10.1.{idx + 1}",
        )
        assert login_res.status_code == 302

        home_res = client.get("/app/", follow=True)
        assert home_res.status_code == 200
        sections = home_res.context["shell_nav_sections"]
        assert sections, f"{role_key} received empty sidebar navigation"
        for sec_name, items in sections.items():
            for item in items:
                nav_res = client.get(item["url"], follow=True)
                assert nav_res.status_code < 400, (
                    f"{role_key} sidebar link [{sec_name} -> {item['label']} ({item['url']})] returned {nav_res.status_code}"
                )

        cache.clear()
        api = APIClient()
        tok = api.post(
            "/api/v1/auth/token/",
            {"email": email, "password": PASSWORD},
            format="json",
            REMOTE_ADDR=f"10.10.2.{idx + 1}",
        )
        assert tok.status_code == 200
        api.credentials(HTTP_AUTHORIZATION=f"Bearer {tok.json()['access']}", HTTP_X_ORGANIZATION=org_a.slug)
        me = api.get("/api/v1/auth/me/")
        assert me.status_code == 200
        assert any(o["slug"] == org_a.slug for o in me.json()["organizations"])


def test_ui_created_site_scoped_and_admin_users_can_perform_role_actions(client, org_a, owner_a, site_a1, make_asset):
    """Newly UI-created Admin (all_sites), Planner, Asset Mgr, Service Mgr, Technician, and Client perform core actions."""
    asset = make_asset(org_a, site_a1, "ACT-ASSET-01")

    admin_u, _ = _ui_invite(
        client, owner_a, org_a, email="ui.admin@alpha.test", full_name="UI Admin", role_key="admin", all_sites=True,
    )
    client.force_login(admin_u)
    for url in ("/app/users/invite/", "/app/roles/new/", "/app/sites/new/", "/app/portal/accounts/"):
        assert client.get(url).status_code == 200, f"GET {url} failed for UI-created admin"

    plan_u, plan_m = _ui_invite(
        client, owner_a, org_a, email="ui.planner@alpha.test", full_name="UI Planner", role_key="maintenance_planner", site=site_a1,
    )
    client.force_login(plan_u)
    assert client.get("/app/checklists/new/").status_code == 200

    am_u, _ = _ui_invite(
        client, owner_a, org_a, email="ui.assetmgr@alpha.test", full_name="UI Asset Mgr", role_key="asset_manager", site=site_a1,
    )
    client.force_login(am_u)
    assert client.post("/app/assets/categories/", {"name": "Site Compressors", "description": "Air", "is_active": "on"}).status_code == 302

    sm_u, sm_m = _ui_invite(
        client, owner_a, org_a, email="ui.servicemgr@alpha.test", full_name="UI Service Mgr", role_key="service_manager", site=site_a1,
    )
    client.force_login(sm_u)
    assert client.get("/app/portal/accounts/").status_code == 200
    assert client.get("/app/sla/profiles/new/").status_code == 200
    assert rbac.has_permission(sm_m, "sla.manage", site_a1)

    tech_u, tech_m = _ui_invite(
        client, owner_a, org_a, email="ui.tech@alpha.test", full_name="UI Technician", role_key="technician", site=site_a1,
    )
    client.force_login(tech_u)
    assert client.get("/app/workspace/profile/").status_code == 200
    ws_prof = WorkspaceTechProfile.objects.filter(organization=org_a, membership=tech_m).first()
    assert ws_prof is not None
    assert ws_prof.primary_site_id == site_a1.pk

    tpl = checklist_services.create_template(org_a, actor=owner_a, name="Daily Chiller Check", work_type="")
    checklist_services.add_item(tpl, prompt="Visual check", item_type="BOOLEAN", actor=owner_a)
    tpl = checklist_services.activate_template(tpl, actor=owner_a)

    now = timezone.now()
    wo = wo_services.create_work_order(
        org_a, membership=plan_m, actor=plan_u, site=site_a1, asset=asset,
        title="Inspect Chiller", work_type="PREVENTIVE", priority="MEDIUM",
        due_at=now + timedelta(days=1), estimated_hours=1,
    )
    wo = wo_services.plan_work_order(
        wo, membership=plan_m, actor=plan_u,
        planned_start=now + timedelta(hours=1), planned_end=now + timedelta(hours=2),
    )
    assert tech_m in list(available_technicians(wo))
    wo = wo_services.assign_work_order(wo, membership=plan_m, actor=plan_u, assignee_id=tech_m.pk)
    wo = wo_services.dispatch_work_order(wo, membership=plan_m, actor=plan_u)
    wo = workspace_services.start_job(wo, membership=tech_m, actor=tech_u)
    insp = checklist_services.start_inspection(org_a, template=tpl, membership=tech_m, actor=tech_u, work_order=wo)
    assert insp.pk is not None

    cl_u, cl_m = _ui_invite(
        client, owner_a, org_a, email="ui.client@alpha.test", full_name="UI Client", role_key="client_requester", site=site_a1,
    )
    img = SimpleUploadedFile("evidence.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", content_type="image/png")
    sr = portal_services.create_portal_service_request(
        cl_m, asset=asset, title="Pump leak", description="Water dripping under base",
        severity="MEDIUM", attachments=[img], actor=cl_u,
    )
    att = incident_selectors.evidence_for(org_a, sr).first()
    assert att is not None
    client.force_login(cl_u)
    assert client.get(f"/app/files/{att.pk}/download/").status_code == 200
    assert client.get(f"/media/{att.file.name}").status_code == 200


def test_deactivated_user_reinvited_and_invited_user_email_activation(client, org_a, org_b, owner_a, owner_b, site_a1, make_asset, django_capture_on_commit_callbacks):
    """Deactivated user invited into another org (with or without password) is re-enabled and portal grants sync on activation."""
    asset = make_asset(org_a, site_a1, "ACT-PORTAL-01")

    m_a = tenancy.invite_member(
        org_a, email="rejoin.user@alpha.test", full_name="Rejoin User",
        role_ids=[rbac.system_role_by_key(org_a, "technician").pk],
        actor=owner_a, password=PASSWORD,
    )
    tenancy.set_member_active(m_a, active=False, actor=owner_a)
    m_a.user.refresh_from_db()
    assert m_a.user.is_active is False

    m_b = tenancy.invite_member(
        org_b, email="rejoin.user@alpha.test", full_name="Rejoin User",
        role_ids=[rbac.system_role_by_key(org_b, "technician").pk],
        actor=owner_b, password=PASSWORD,
    )
    m_b.user.refresh_from_db()
    assert m_b.user.is_active is True
    assert client.post("/accounts/login/", {"username": "rejoin.user@alpha.test", "password": PASSWORD}, REMOTE_ADDR="10.10.3.1").status_code == 302

    # Invited client without password -> activate link -> user active & PortalAssetGrant created
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        u_cl, m_cl = _ui_invite(
            client, owner_a, org_a, email="invited.client@alpha.test", full_name="Invited Client",
            role_key="client_requester", site=site_a1, password=None,
        )
    assert m_cl.status == Membership.Status.INVITED
    assert len(mail.outbox) == 1
    path = "/" + re.search(r"https?://\S+/accounts/activate/\S+", mail.outbox[0].body).group(0).split("/", 3)[3]
    client.logout()
    set_url = client.get(path, follow=True).redirect_chain[-1][0]
    assert client.post(set_url, {"new_password1": PASSWORD, "new_password2": PASSWORD}).status_code == 302
    pa = PortalAccount.objects.get(membership=m_cl)
    assert PortalAssetGrant.objects.filter(portal_account=pa, asset=asset).exists()


def test_role_change_invalidates_sidebar_cache_and_syncs_profiles_and_string_uuid_assignments(client, org_a, owner_a, site_a1):
    """Role transitions sync PortalAccount/TechnicianProfile, handle string UUID assignments, and immediately refresh sidebar nav."""
    tech_role = rbac.system_role_by_key(org_a, "technician")
    am_role = rbac.system_role_by_key(org_a, "asset_manager")
    client_role = rbac.system_role_by_key(org_a, "client_requester")

    m = tenancy.invite_member(
        org_a,
        email="role.switch@alpha.test",
        full_name="Role Switcher",
        assignments=[{"role_id": str(tech_role.pk), "site_id": str(site_a1.pk)}],
        actor=owner_a,
        password=PASSWORD,
    )

    client.force_login(m.user)
    res_before = client.get("/app/")
    assert "Field Execution" in res_before.context["shell_nav_sections"]

    tenancy.update_member(
        m,
        actor=owner_a,
        assignments=[{"role_id": str(am_role.pk), "site_id": str(site_a1.pk)}],
    )
    res_after = client.get("/app/")
    assert "Asset Lifecycle" in res_after.context["shell_nav_sections"]

    # Adding client_requester via add_role_assignment also provisions PortalAccount
    m2 = tenancy.invite_member(
        org_a, email="promoted.client@alpha.test", full_name="Promoted Client",
        assignments=[{"role_id": str(am_role.pk), "site_id": str(site_a1.pk)}],
        actor=owner_a, password=PASSWORD,
    )
    tenancy.add_role_assignment(m2, role_id=str(client_role.pk), site_id=str(site_a1.pk), actor=owner_a)
    assert PortalAccount.objects.filter(membership=m2).exists()


def test_platform_owner_credentials_activates_invited_owner_for_jwt_login(client, platform_admin):
    """Platform Admin setting an invited owner's credentials activates the owner membership so JWT API works immediately."""
    org2, m2 = tenancy.create_organization(
        name="Cred Activation Co",
        owner_email="owner.cred@credco.test",
        owner_name="Owner Cred",
        actor=platform_admin,
    )
    assert m2.status == Membership.Status.INVITED
    client.force_login(platform_admin)
    resp = client.post(f"/platform/organizations/{org2.pk}/owner-credentials/", {"new_password": PASSWORD})
    assert resp.status_code == 302
    m2.refresh_from_db()
    assert m2.status == Membership.Status.ACTIVE

    cache.clear()
    api = APIClient()
    tok = api.post(
        "/api/v1/auth/token/",
        {"email": "owner.cred@credco.test", "password": PASSWORD},
        format="json",
        REMOTE_ADDR="10.10.4.1",
    )
    assert tok.status_code == 200
    api.credentials(HTTP_AUTHORIZATION=f"Bearer {tok.json()['access']}", HTTP_X_ORGANIZATION=org2.slug)
    assert api.get("/api/v1/auth/me/").json()["organizations"][0]["slug"] == org2.slug
