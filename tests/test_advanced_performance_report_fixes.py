"""Regression tests for FieldOps_Nexus_Advanced_Performance_Testing_Report.xlsx defects (DEF-003..DEF-011)."""
from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.api import _FALLBACK_THROTTLE_CACHE
from apps.checklists.models import ChecklistItem, ChecklistTemplate
from apps.core.exceptions import ValidationFailed
from apps.incidents import services as inc_svc
from apps.incidents.forms import RequestForm
from apps.portal.forms import PortalServiceRequestForm
from apps.portal.models import PortalAccount
from apps.workorders import services as wo_svc
from apps.workorders.forms import AssignForm
from apps.workorders.models import WorkOrder
from apps.workspace.models import TechnicianProfile

pytestmark = pytest.mark.django_db


def test_def_003_my_jobs_mine_view_o1_queries_and_pagination(client, p3):
    """DEF-003: GET /app/work-orders/mine/ must scale in O(1) queries with pagination and zero writes."""
    org = p3["org"]
    site = p3["site"]
    asset = p3["asset"]
    planner = p3["planner"]
    tech = p3["tech"]

    tp, _ = TechnicianProfile.objects.get_or_create(organization=org, membership=tech)
    tp.max_active_jobs = 100
    tp.save(update_fields=["max_active_jobs"])

    for i in range(6):
        tmpl = ChecklistTemplate.objects.create(
            organization=org,
            key=uuid.uuid4(),
            version=1,
            name=f"Mine Perf Template {i}",
            work_type="PREVENTIVE",
            status="ACTIVE",
            is_required=True,
        )
        ChecklistItem.objects.create(
            organization=org, template=tmpl, position=1, prompt="Safety verified?", item_type="BOOLEAN", required=True
        )

    now = timezone.now()
    for i in range(30):
        wo = wo_svc.create_work_order(
            org,
            site_id=site.pk,
            asset=asset,
            title=f"Assigned Perf Job {i:02d}",
            work_type=WorkOrder.WorkType.PREVENTIVE,
            priority="MEDIUM",
            actor=planner.user,
            membership=planner,
        )
        wo = wo_svc.plan_work_order(
            wo,
            membership=planner,
            actor=planner.user,
            planned_start=now + timedelta(hours=10 + i * 3),
            planned_end=now + timedelta(hours=12 + i * 3),
            due_at=now + timedelta(hours=13 + i * 3),
            estimated_hours=Decimal("1.5"),
        )
        wo = wo_svc.assign_work_order(
            wo,
            membership=planner,
            actor=planner.user,
            assignee_id=tech.pk,
            scheduled_start=now + timedelta(hours=10 + i * 3),
            scheduled_end=now + timedelta(hours=12 + i * 3),
        )
        wo_svc.dispatch_work_order(wo, membership=planner, actor=planner.user)

    client.force_login(tech.user)
    with CaptureQueriesContext(connection) as ctx:
        resp = client.get("/app/work-orders/mine/")

    assert resp.status_code == 200
    assert len(ctx) <= 15, f"Expected O(1) <=15 queries on /app/work-orders/mine/, got {len(ctx)}"
    writes = [q["sql"] for q in ctx if "UPDATE " in q["sql"] and "workorders_workorder" in q["sql"]]
    assert not writes, f"GET /app/work-orders/mine/ must not mutate work orders: {writes}"

    resp_p2 = client.get("/app/work-orders/mine/?page=2")
    assert resp_p2.status_code == 200
    assert "Assigned Perf Job" in resp_p2.content.decode()


def test_def_004_checklists_portal_and_incident_dashboard_o1_queries(client, p3, make_member):
    """DEF-004: /app/checklists/, /app/portal/requests/new/, and /app/incidents/dashboard/ stay within tight query budgets."""
    org = p3["org"]
    planner = p3["planner"]

    for i in range(15):
        tmpl = ChecklistTemplate.objects.create(
            organization=org,
            key=uuid.uuid4(),
            version=1,
            name=f"Protocol Row {i:02d}",
            work_type="PREVENTIVE",
            status="ACTIVE",
            is_required=(i % 2 == 0),
        )
        for j in range(4):
            ChecklistItem.objects.create(
                organization=org,
                template=tmpl,
                position=j + 1,
                prompt=f"Item {j + 1}",
                item_type="BOOLEAN",
                required=True,
            )

    client.force_login(planner.user)
    with CaptureQueriesContext(connection) as chk_ctx:
        r_chk = client.get("/app/checklists/")
    assert r_chk.status_code == 200
    assert "Protocol Row 00" in r_chk.content.decode()
    assert len(chk_ctx) <= 13, f"/app/checklists/ executed {len(chk_ctx)} queries (expected O(1) <= 13)"

    portal_m = make_member(org, "portal.perf@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org,
        membership=portal_m,
        company_name="Perf Client",
        auto_grant_assets=True,
        is_enabled=True,
    )
    client.force_login(portal_m.user)
    with CaptureQueriesContext(connection) as port_ctx:
        r_port = client.get("/app/portal/requests/new/")
    assert r_port.status_code == 200
    assert len(port_ctx) <= 18, f"/app/portal/requests/new/ executed {len(port_ctx)} queries"

    client.force_login(p3["ops"].user)
    with CaptureQueriesContext(connection) as dash_ctx:
        r_dash = client.get("/app/incidents/dashboard/")
    assert r_dash.status_code == 200
    assert len(dash_ctx) <= 28, f"/app/incidents/dashboard/ executed {len(dash_ctx)} queries"


def test_def_011_inventory_reservations_and_stock_consolidated_queries(client, inv_):
    """DEF-011: Inventory reservations & stock list views consolidate KPI/warehouse queries."""
    stores = inv_["stores"]
    client.force_login(stores.user)

    with CaptureQueriesContext(connection) as res_ctx:
        r_res = client.get("/app/inventory/reservations/")
    assert r_res.status_code == 200
    assert len(res_ctx) <= 11, f"/app/inventory/reservations/ executed {len(res_ctx)} queries"

    with CaptureQueriesContext(connection) as stk_ctx:
        r_stk = client.get("/app/inventory/stock/")
    assert r_stk.status_code == 200
    assert len(stk_ctx) <= 12, f"/app/inventory/stock/ executed {len(stk_ctx)} queries"


def test_def_006_assign_form_allows_shifted_slot_and_concurrent_conflict_message(client, p3):
    """DEF-006: Assigning with shifted non-overlapping slot works; concurrent slot conflict reports domain error."""
    org = p3["org"]
    site = p3["site"]
    asset = p3["asset"]
    planner = p3["planner"]
    tech = p3["tech"]

    now = timezone.now()
    t1 = now + timedelta(hours=2)
    wo1 = wo_svc.create_work_order(
        org, site_id=site.pk, asset=asset, title="First Slot Job", work_type="CORRECTIVE",
        priority="MEDIUM", actor=planner.user, membership=planner,
    )
    wo1 = wo_svc.plan_work_order(
        wo1, membership=planner, actor=planner.user,
        planned_start=t1, planned_end=t1 + timedelta(hours=2),
        due_at=t1 + timedelta(days=2), estimated_hours=Decimal("1.0"),
    )
    wo_svc.assign_work_order(
        wo1, membership=planner, actor=planner.user,
        assignee_id=tech.pk, scheduled_start=t1, scheduled_end=t1 + timedelta(hours=2),
    )

    wo2 = wo_svc.create_work_order(
        org, site_id=site.pk, asset=asset, title="Shifted Slot Job", work_type="CORRECTIVE",
        priority="MEDIUM", actor=planner.user, membership=planner,
    )
    wo2 = wo_svc.plan_work_order(
        wo2, membership=planner, actor=planner.user,
        planned_start=t1, planned_end=t1 + timedelta(hours=2),
        due_at=t1 + timedelta(days=2), estimated_hours=Decimal("1.0"),
    )

    # Shifted non-overlapping window in POST must succeed cleanly (no bogus invalid_choice)
    form_shifted = AssignForm(
        {
            "assigned_to": str(tech.pk),
            "scheduled_start": timezone.localtime(t1 + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
            "scheduled_end": timezone.localtime(t1 + timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M"),
            "expected_version": wo2.version,
        },
        membership=planner,
        site=site,
        work_order=wo2,
    )
    assert form_shifted.is_valid(), form_shifted.errors

    # Conflicting slot submitted concurrently reaches domain validation with explicit conflict message
    client.force_login(planner.user)
    resp = client.post(
        f"/app/work-orders/{wo2.pk}/assign/",
        {
            "assigned_to": str(tech.pk),
            "scheduled_start": timezone.localtime(t1).strftime("%Y-%m-%dT%H:%M"),
            "scheduled_end": timezone.localtime(t1 + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "expected_version": wo2.version,
        },
        follow=True,
    )
    wo2.refresh_from_db()
    assert wo2.status == WorkOrder.Status.PLANNED
    body = resp.content.decode()
    assert resp.status_code == 200
    assert "not one of the available choices" not in body.lower()
    assert "overlapping active assignment" in body.lower()


def test_def_008_service_request_description_rejects_oversized_60kb_payload(p3, as_user, make_member):
    """DEF-008: 60 KB service request descriptions must be refused across service, forms, and API."""
    org = p3["org"]
    site = p3["site"]
    asset = p3["asset"]
    ops = p3["ops"]
    oversized = "Oil leak detected. " + ("A" * 60000)

    with pytest.raises(ValidationFailed) as exc_info:
        inc_svc.create_request(
            org, asset=asset, reporter=ops, actor=ops.user,
            title="Oversized Payload Check", description=oversized,
            severity="MEDIUM", service_impact="NONE",
        )
    assert exc_info.value.code == "description_too_long"

    sr_valid = inc_svc.create_request(
        org, asset=asset, reporter=ops, actor=ops.user,
        title="Valid Update Check", description="Short summary",
        severity="MEDIUM", service_impact="NONE",
    )
    with pytest.raises(ValidationFailed) as upd_exc:
        inc_svc.update_request(sr_valid, actor=ops.user, description=oversized)
    assert upd_exc.value.code == "description_too_long"

    req_form = RequestForm(
        {
            "asset": str(asset.pk),
            "kind": "INCIDENT",
            "title": "Form Payload Check",
            "description": oversized,
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
        assets=asset.__class__.objects.filter(pk=asset.pk),
    )
    assert not req_form.is_valid()
    assert "description" in req_form.errors

    portal_m = make_member(org, "portal.desc@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org, membership=portal_m, company_name="Acme", auto_grant_assets=True, is_enabled=True
    )
    portal_form = PortalServiceRequestForm(
        {
            "title": "Portal Payload Check",
            "site": str(site.pk),
            "asset": str(asset.pk),
            "description": oversized,
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
        organization=org,
        membership=portal_m,
    )
    assert not portal_form.is_valid()
    assert "description" in portal_form.errors

    api = as_user(ops.user, org)
    r_api = api.post(
        "/api/v1/service-requests/",
        {
            "asset": str(asset.pk),
            "kind": "INCIDENT",
            "title": "API Payload Check",
            "description": oversized,
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
        format="json",
    )
    assert r_api.status_code == 400


@override_settings(
    REST_FRAMEWORK={
        "DEFAULT_AUTHENTICATION_CLASSES": [
            "apps.accounts.auth.FieldOpsJWTAuthentication",
            "rest_framework.authentication.SessionAuthentication",
        ],
        "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
        "DEFAULT_THROTTLE_RATES": {"anon": "30/min", "user": "600/min", "login": "5/min", "refresh": "60/min", "token_resolve": "60/min"},
    }
)
def test_def_009_api_login_throttle_isolates_users_sharing_ip(org_a, make_member):
    """DEF-009: Login throttle bursts/failures by one user must not block valid logins for other users on same IP."""
    from axes.handlers.proxy import AxesProxyHandler
    from axes.models import AccessAttempt

    cache.clear()
    _FALLBACK_THROTTLE_CACHE.clear()
    AxesProxyHandler.reset_attempts()
    AccessAttempt.objects.all().delete()

    valid_m = make_member(org_a, "valid.nat.user@alpha.test", "technician")
    client_ip = "198.51.100.77"
    api = APIClient()

    for idx in range(7):
        resp = api.post(
            "/api/v1/auth/token/",
            {"email": "noisy.attacker@alpha.test", "password": f"WrongPass!{idx}"},
            format="json",
            REMOTE_ADDR=client_ip,
        )
        assert resp.status_code in (401, 429)

    from .conftest import PASSWORD

    valid_resp = api.post(
        "/api/v1/auth/token/",
        {"email": valid_m.user.email, "password": PASSWORD},
        format="json",
        REMOTE_ADDR=client_ip,
    )
    assert valid_resp.status_code == 200, valid_resp.content


def test_def_009_web_login_throttle_does_not_block_valid_user_on_shared_ip(client, org_a, make_member, settings):
    """DEF-009 (web): failures for unknown/other accounts from one IP must not
    lock out a valid user logging in via /accounts/login/ from the same IP,
    while the pure-IP spray bucket for unknown identifiers still applies."""
    from axes.handlers.proxy import AxesProxyHandler
    from axes.models import AccessAttempt

    from apps.accounts.views import _WEB_LOGIN_FALLBACK_CACHE

    cache.clear()
    _FALLBACK_THROTTLE_CACHE.clear()
    _WEB_LOGIN_FALLBACK_CACHE.clear()
    AxesProxyHandler.reset_attempts()
    AccessAttempt.objects.all().delete()
    settings.WEB_LOGIN_IP_FAILURE_LIMIT = 5

    valid_m = make_member(org_a, "valid.web.nat.user@alpha.test", "technician")
    client_ip = "198.51.100.88"

    for idx in range(7):
        resp = client.post(
            "/accounts/login/",
            {"username": "noisy.attacker@alpha.test", "password": f"WrongPass!{idx}"},
            REMOTE_ADDR=client_ip,
        )
        assert resp.status_code in (200, 429)

    from .conftest import PASSWORD

    valid_resp = client.post(
        "/accounts/login/",
        {"username": valid_m.user.email, "password": PASSWORD},
        REMOTE_ADDR=client_ip,
    )
    assert valid_resp.status_code == 302, valid_resp.content


def test_def_004_my_work_dashboard_metrics_single_aggregate(client, p3):
    """DEF-004 remainder: get_my_work_dashboard consolidates its three KPI
    COUNTs into one aggregate (plus trend + labour = 3 queries total)."""
    from apps.dashboards.metrics import get_my_work_dashboard, parse_date_window
    from apps.tenancy.models import Membership

    org = p3["org"]
    now = timezone.now()
    wo = wo_svc.create_work_order(
        org, site_id=p3["site"].pk, asset=p3["asset"], title="My Work KPI Job",
        work_type=WorkOrder.WorkType.CORRECTIVE, priority="MEDIUM",
        actor=p3["planner"].user, membership=p3["planner"],
    )
    wo = wo_svc.plan_work_order(
        wo, membership=p3["planner"], actor=p3["planner"].user,
        planned_start=now + timedelta(hours=2), planned_end=now + timedelta(hours=4),
        due_at=now + timedelta(days=1), estimated_hours=Decimal("1.0"),
    )
    wo_svc.assign_work_order(
        wo, membership=p3["planner"], actor=p3["planner"].user,
        assignee_id=p3["tech"].pk,
        scheduled_start=now + timedelta(hours=2), scheduled_end=now + timedelta(hours=4),
    )

    membership = (
        Membership.objects.select_related("user", "organization").get(pk=p3["tech"].pk)
    )
    start_dt, end_dt = parse_date_window(None, None)
    with CaptureQueriesContext(connection) as ctx:
        data = get_my_work_dashboard(membership, start_dt, end_dt)
    assert len(ctx) <= 4, f"get_my_work_dashboard executed {len(ctx)} queries (expected <= 4)"
    assert data["kpis"]["open_jobs"] == 1
    assert data["kpis"]["active_in_progress"] == 0
    assert data["kpis"]["completed_in_window"] == 0


def test_def_005_save_responses_bulk_upsert(client, p3):
    """DEF-005: checklist answers save via bulk_create/bulk_update (one INSERT
    / one UPDATE for the response table), preserving upsert + blank-untouched
    + caller-order semantics."""
    from apps.checklists import services as cl_svc
    from apps.checklists.models import InspectionResponse

    org = p3["org"]
    planner = p3["planner"]
    tech = p3["tech"]
    tpl = ChecklistTemplate.objects.create(
        organization=org, key=uuid.uuid4(), version=1, name="Bulk Answer Template",
        work_type="PREVENTIVE", status="ACTIVE", is_required=True,
    )
    items = [
        ChecklistItem.objects.create(
            organization=org, template=tpl, position=i + 1, prompt=f"Bulk item {i + 1}",
            item_type="BOOLEAN", required=True,
        )
        for i in range(3)
    ]

    now = timezone.now()
    wo = wo_svc.create_work_order(
        org, site_id=p3["site"].pk, asset=p3["asset"], title="Bulk Answer Job",
        work_type=WorkOrder.WorkType.PREVENTIVE, priority="MEDIUM",
        actor=planner.user, membership=planner,
    )
    wo = wo_svc.plan_work_order(
        wo, membership=planner, actor=planner.user,
        planned_start=now + timedelta(hours=1), planned_end=now + timedelta(hours=3),
        due_at=now + timedelta(days=1), estimated_hours=Decimal("1.0"),
    )
    wo = wo_svc.assign_work_order(
        wo, membership=planner, actor=planner.user, assignee_id=tech.pk,
        scheduled_start=now + timedelta(hours=1), scheduled_end=now + timedelta(hours=3),
    )
    wo = wo_svc.dispatch_work_order(wo, membership=planner, actor=planner.user)
    wo_svc.transition(wo, "start", actor=tech.user, membership=tech)

    insp = cl_svc.start_inspection(
        org, template=tpl, membership=tech, actor=tech.user, work_order=wo,
    )
    answers = {str(item.pk): True for item in items}
    with CaptureQueriesContext(connection) as create_ctx:
        saved = cl_svc.save_responses(insp, answers, membership=tech, actor=tech.user)
    assert [str(r.item_id) for r in saved] == list(answers)
    inserts = [q["sql"] for q in create_ctx
               if q["sql"].lstrip().upper().startswith("INSERT")
               and "checklists_inspectionresponse" in q["sql"]]
    assert len(inserts) == 1, f"expected one bulk INSERT, got {len(inserts)}"
    assert InspectionResponse.objects.filter(inspection=insp).count() == 3

    update_answers = {str(items[0].pk): False, str(items[1].pk): True, str(items[2].pk): ""}
    with CaptureQueriesContext(connection) as update_ctx:
        saved2 = cl_svc.save_responses(insp, update_answers, membership=tech, actor=tech.user)
    assert [str(r.item_id) for r in saved2] == [str(items[0].pk), str(items[1].pk)]
    updates = [q["sql"] for q in update_ctx
               if q["sql"].lstrip().upper().startswith("UPDATE")
               and "checklists_inspectionresponse" in q["sql"]]
    assert len(updates) == 1, f"expected one bulk UPDATE, got {len(updates)}"

    rows = {str(r.item_id): r for r in InspectionResponse.objects.filter(inspection=insp)}
    assert len(rows) == 3
    assert rows[str(items[0].pk)].value_bool is False
    assert rows[str(items[0].pk)].is_exception is True
    assert rows[str(items[2].pk)].value_bool is True  # blank answer left untouched
