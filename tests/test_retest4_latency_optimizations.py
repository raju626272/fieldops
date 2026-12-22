"""Regression tests for login/landing and Retest-4 slow-page latency optimizations."""
from __future__ import annotations

import time

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext

from apps.assets import hierarchy as asset_hierarchy
from apps.audit import services as audit_services
from apps.incidents import services as incident_services
from apps.portal.models import PortalAccount
from apps.rbac import services as rbac
from apps.tenancy.models import Membership
from apps.ui.pagination import CachedPageSummary
from apps.workorders import services as wo_services
from apps.workorders.models import WorkOrder
from tests.conftest import PASSWORD

pytestmark = pytest.mark.django_db
User = get_user_model()


def _set_fresh_activity_session(client) -> None:
    session = client.session
    session["_last_activity_ts"] = int(time.time())
    session.save()


def test_login_single_session_write_no_user_prelookup_and_no_immediate_idle_update(client, org_a, make_member):
    """Clean POST /accounts/login/ skips user pre-lookup, skips INVITED savepoint, and inserts session once."""
    member = make_member(org_a, "fast.login.disp@alpha.test", "service_dispatcher")
    cache.clear()

    with CaptureQueriesContext(connection) as q_login:
        resp = client.post("/accounts/login/", {"username": member.user.email, "password": PASSWORD})
    assert resp.status_code == 302
    assert resp["Location"] == "/app/"

    sqls = [q["sql"] for q in q_login.captured_queries]
    assert not any('SELECT 1 AS "a" FROM "accounts_user"' in s for s in sqls)
    assert len([s for s in sqls if 'FROM "accounts_user"' in s and s.lstrip().upper().startswith("SELECT")]) == 1
    session_inserts = [s for s in sqls if 'INSERT INTO "django_session"' in s]
    session_updates = [s for s in sqls if 'UPDATE "django_session"' in s]
    assert len(session_inserts) == 1
    assert len(session_updates) == 0

    with CaptureQueriesContext(connection) as q_home:
        home_resp = client.get("/app/")
    assert home_resp.status_code == 200
    assert not any('UPDATE "django_session"' in q["sql"] for q in q_home.captured_queries)


def test_invited_user_activation_still_commits_without_outer_savepoint_overhead(client, org_a):
    role = rbac.system_role_by_key(org_a, "technician")
    user = User.objects.create_user(email="invited.activate@alpha.test", password=PASSWORD, full_name="Invited Tech")
    invited = Membership.objects.create(organization=org_a, user=user, status=Membership.Status.INVITED)
    rbac.set_membership_roles(invited, [role], actor=None, system=True)
    assert invited.status == Membership.Status.INVITED

    resp = client.post("/accounts/login/", {"username": invited.user.email, "password": PASSWORD})
    assert resp.status_code == 302
    invited.refresh_from_db()
    assert invited.status == Membership.Status.ACTIVE


def test_client_login_redirects_directly_to_portal_while_app_home_keeps_redirect(client, org_a, make_member):
    client_m = make_member(org_a, "portal.fast.redir@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org_a,
        membership=client_m,
        company_name="Fast Redirect Co",
        is_enabled=True,
    )

    resp = client.post("/accounts/login/", {"username": client_m.user.email, "password": PASSWORD})
    assert resp.status_code == 302
    assert resp["Location"] == "/app/portal/"

    home_resp = client.get("/app/")
    assert home_resp.status_code == 302
    assert home_resp["Location"] == "/app/portal/"


@override_settings(READ_CACHE_ENABLED=True)
@pytest.mark.parametrize(
    "role_key",
    ["service_dispatcher", "maintenance_planner", "stores_manager", "auditor"],
)
def test_home_dashboard_warm_cache_and_audit_isolation(client, org_a, make_member, owner_a, role_key):
    cache.clear()
    member = make_member(org_a, f"home.{role_key}@alpha.test", role_key)
    client.force_login(member.user)
    _set_fresh_activity_session(client)

    cold_resp = client.get("/app/")
    assert cold_resp.status_code == 200

    with CaptureQueriesContext(connection) as q_warm:
        warm_resp = client.get("/app/")
    assert warm_resp.status_code == 200
    assert len(q_warm) <= 2

    # Non-audit personas keep warm home cache even when auth.login records an AuditLog event.
    audit_services.record("auth.login", actor=owner_a, organization=org_a, target=owner_a, target_repr=owner_a.email)
    with CaptureQueriesContext(connection) as q_after_login_audit:
        resp_after = client.get("/app/")
    assert resp_after.status_code == 200
    if role_key != "auditor":
        assert len(q_after_login_audit) <= 2


@override_settings(READ_CACHE_ENABLED=True)
def test_incidents_dashboard_repeated_assets_and_warm_cache(client, org_a, site_a1, make_asset, make_member, owner_a):
    cache.clear()
    a1 = make_asset(org_a, site_a1, "REP-01")
    a2 = make_asset(org_a, site_a1, "REP-02")
    reporter = make_member(org_a, "rep.inc.dash@alpha.test", "service_dispatcher")

    for i in range(3):
        incident_services.create_request(
            org_a, asset=a1, reporter=reporter, actor=reporter.user, title=f"Failure A1 #{i}", severity="HIGH",
            override_duplicate=True, override_reason="Repeated test failure simulation",
        )
    for i in range(2):
        incident_services.create_request(
            org_a, asset=a2, reporter=reporter, actor=reporter.user, title=f"Failure A2 #{i}", severity="LOW",
            override_duplicate=True, override_reason="Repeated test failure simulation",
        )

    client.force_login(owner_a)
    _set_fresh_activity_session(client)

    cold = client.get("/app/incidents/dashboard/")
    assert cold.status_code == 200
    repeated = cold.context["repeated_assets"]
    assert len(repeated) == 2
    assert repeated[0]["asset__asset_tag"] == "REP-01"
    assert repeated[0]["report_count"] == 3
    assert repeated[1]["asset__asset_tag"] == "REP-02"
    assert repeated[1]["report_count"] == 2

    with CaptureQueriesContext(connection) as q_warm:
        warm = client.get("/app/incidents/dashboard/")
    assert warm.status_code == 200
    assert warm.context["counts"]["open"] == 5
    assert len(q_warm) <= 2


@override_settings(READ_CACHE_ENABLED=True)
def test_portal_request_new_no_cursor_no_duplicate_role_and_caches(client, org_a, site_a1, make_asset, make_member):
    cache.clear()
    asset = make_asset(org_a, site_a1, "PORTAL-FAST-1")
    client_m = make_member(org_a, "portal.fast.form@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org_a,
        membership=client_m,
        company_name="Portal Fast Co",
        is_enabled=True,
        auto_grant_assets=True,
    )

    client.force_login(client_m.user)
    _set_fresh_activity_session(client)

    with CaptureQueriesContext(connection) as q_cold:
        cold = client.get("/app/portal/requests/new/")
    assert cold.status_code == 200
    assert asset.asset_tag in cold.content.decode()
    assert not any("DECLARE " in q["sql"] for q in q_cold.captured_queries)
    role_queries = [q["sql"] for q in q_cold.captured_queries if 'FROM "rbac_membershiprole"' in q["sql"] and '"site_id"' in q["sql"] and "JOIN" not in q["sql"]]
    assert len(role_queries) <= 1

    with CaptureQueriesContext(connection) as q_warm:
        warm = client.get("/app/portal/requests/new/")
    assert warm.status_code == 200
    assert asset.asset_tag in warm.content.decode()
    assert len(q_warm) <= 2

    # POST still validates site/asset membership accurately and creates request.
    post = client.post(
        "/app/portal/requests/new/",
        {
            "site": str(site_a1.pk),
            "asset": str(asset.pk),
            "title": "Pump seal weeping during startup",
            "severity": "MEDIUM",
            "service_impact": "DEGRADED",
            "description": "Minor weeping noticed at main mechanical seal.",
        },
    )
    assert post.status_code == 302
    assert "/app/portal/?created=" in post["Location"]


@override_settings(READ_CACHE_ENABLED=True)
def test_audit_list_and_asset_hierarchy_warm_cache_and_hierarchy_counts(
    client, org_a, site_a1, make_asset, make_member, owner_a
):
    cache.clear()
    root_asset = make_asset(org_a, site_a1, "ROOT-100")
    child_asset = make_asset(org_a, site_a1, "CHILD-101")
    asset_hierarchy.add_component(root_asset, child_asset, actor=owner_a)

    wo = wo_services.create_work_order(
        org_a, site_id=site_a1.pk, asset=root_asset, title="Audit Filter WO",
        work_type=WorkOrder.WorkType.CORRECTIVE, priority="LOW",
        actor=owner_a, membership=Membership.objects.get(organization=org_a, user=owner_a),
    )
    assert wo.pk is not None

    asset_mgr = make_member(org_a, "asset.fast@alpha.test", "asset_manager")
    client.force_login(asset_mgr.user)
    _set_fresh_activity_session(client)
    cold_h = client.get("/app/assets/hierarchy/")
    assert cold_h.status_code == 200
    assert cold_h.context["total_assemblies"] == 1
    assert cold_h.context["roots"][0].child_count == 1
    with CaptureQueriesContext(connection) as q_hier_warm:
        warm_h = client.get("/app/assets/hierarchy/")
    assert warm_h.status_code == 200
    assert len(q_hier_warm) <= 2

    auditor_m = make_member(org_a, "audit.fast@alpha.test", "auditor")
    client.force_login(auditor_m.user)
    _set_fresh_activity_session(client)
    cold_a = client.get("/app/audit/")
    assert cold_a.status_code == 200
    with CaptureQueriesContext(connection) as q_audit_warm:
        warm_a = client.get("/app/audit/")
    assert warm_a.status_code == 200
    assert len(q_audit_warm) <= 2


def test_cached_page_summary_supports_elided_pagination():
    raw_page = Paginator(list(range(120)), 10).get_page(5)
    summary = CachedPageSummary(raw_page, include_items=True)
    assert len(summary) == 10
    assert list(summary) == list(range(40, 50))
    assert summary.has_previous() and summary.previous_page_number() == 4
    assert summary.has_next() and summary.next_page_number() == 6
    elided = list(summary.paginator.get_elided_page_range(summary.number, on_each_side=1, on_ends=1))
    assert 5 in elided
    assert summary.paginator.ELLIPSIS in elided
