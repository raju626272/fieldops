"""Regression tests for performance fixes addressing FieldOps_Nexus_Retest_Report.xlsx."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.core.cache import cache
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.assets import services as asset_services
from apps.audit import services as audit_services
from apps.incidents import services as incident_services
from apps.inventory import services as inv_services
from apps.maintenance import services as pm_services
from apps.portal.models import PortalAccount
from apps.workorders import services as wo_services

pytestmark = pytest.mark.django_db


def _set_session(client, org, membership):
    session = client.session
    session["organization_id"] = str(org.pk)
    session["membership_id"] = str(membership.pk)
    session.save()


def test_retest_portal_requests_new_and_dashboard_skip_redundant_grant_sync_and_counts(
    client, org_a, site_a1, make_asset, make_member
):
    """RT-05/RT-45/RT-47: Portal request form & dashboard cache grant sync and avoid duplicate COUNT queries."""
    cache.clear()
    client_m = make_member(org_a, "rt_portal@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org_a,
        membership=client_m,
        company_name="Portal Co",
        is_enabled=True,
        auto_grant_assets=True,
    )
    a1 = make_asset(org_a, site_a1, "RT-PA-01")
    make_asset(org_a, site_a1, "RT-PA-02")
    incident_services.create_request(
        org_a, asset=a1, reporter=client_m, actor=client_m.user,
        title="Seal dripping slightly", description="Minor leak at seal housing",
    )

    client.force_login(client_m.user)
    _set_session(client, org_a, client_m)

    # First visit syncs grants once and renders all granted assets
    r_cold = client.get("/app/portal/requests/new/")
    assert r_cold.status_code == 200
    assert "RT-PA-01" in r_cold.content.decode()
    assert "RT-PA-02" in r_cold.content.decode()

    # Warm visits must not execute any INSERT/UPDATE grant syncs and stay under strict query budget
    with CaptureQueriesContext(connection) as ctx_new:
        r_warm = client.get("/app/portal/requests/new/")
    assert r_warm.status_code == 200
    sqls_new = [q["sql"] for q in ctx_new]
    assert not any(sql.lstrip().startswith(("INSERT", "UPDATE")) for sql in sqls_new)
    assert len(sqls_new) <= 10, f"Too many queries on warm /portal/requests/new/: {len(sqls_new)}"

    # Portal dashboard reuses metrics['total'] and skips grant sync write
    with CaptureQueriesContext(connection) as ctx_dash:
        r_dash = client.get("/app/portal/")
    assert r_dash.status_code == 200
    sqls_dash = [q["sql"] for q in ctx_dash]
    assert not any(sql.lstrip().startswith(("INSERT", "UPDATE")) for sql in sqls_dash)
    assert len(sqls_dash) <= 12, f"Too many queries on /portal/: {len(sqls_dash)}"


def test_retest_incidents_dashboard_consolidated_queries(
    client, org_a, site_a1, make_asset, make_member
):
    """RT-04/RT-31: /app/incidents/dashboard/ consolidates KPI aggregates and avoids redundant subquery joins."""
    disp = make_member(org_a, "rt_disp@alpha.test", "service_dispatcher")
    asset = make_asset(org_a, site_a1, "RT-INC-01")
    incident_services.create_request(
        org_a, asset=asset, reporter=disp, actor=disp.user,
        title="Pressure spike on manifold", description="High discharge reading",
        severity="HIGH", service_impact="DEGRADED",
    )

    client.force_login(disp.user)
    _set_session(client, org_a, disp)

    with CaptureQueriesContext(connection) as ctx:
        resp = client.get("/app/incidents/dashboard/")
    assert resp.status_code == 200
    assert "Pressure spike on manifold" in resp.content.decode()
    assert len(ctx) <= 20, f"Expected <= 20 queries on /incidents/dashboard/, got {len(ctx)}"


def test_retest_audit_list_warm_cache_and_invalidation(client, org_a, site_a1, owner_a, make_member):
    """RT-43: /app/audit/ caches heavy dashboard aggregates across reads and invalidates immediately on audit.record()."""
    cache.clear()
    auditor = make_member(org_a, "rt_aud@alpha.test", "auditor")
    audit_services.record("rt.initial_event", actor=owner_a, organization=org_a, target=site_a1)

    client.force_login(auditor.user)
    _set_session(client, org_a, auditor)

    with CaptureQueriesContext(connection) as ctx_cold:
        r1 = client.get("/app/audit/")
    assert r1.status_code == 200
    assert "rt.initial_event" in r1.content.decode()

    with CaptureQueriesContext(connection) as ctx_warm:
        r2 = client.get("/app/audit/")
    assert r2.status_code == 200
    assert len(ctx_warm) < len(ctx_cold), (
        f"Warm /app/audit/ ({len(ctx_warm)}) should run fewer queries than cold ({len(ctx_cold)})"
    )

    # Recording a new audit event immediately bumps org version and surfaces on next GET
    audit_services.record("rt.fresh_event", actor=owner_a, organization=org_a, target=site_a1)
    r3 = client.get("/app/audit/")
    assert r3.status_code == 200
    assert "rt.fresh_event" in r3.content.decode()


def test_retest_list_views_single_count_pagination(client, org_a, site_a1, make_asset, make_member):
    """RT-22/RT-26/RT-27: Plans, stock balances, and status-filtered work orders avoid duplicate COUNT(*) queries."""
    owner_m = make_asset  # fixture unused directly except org_a
    _ = owner_m
    planner = make_member(org_a, "rt_plan2@alpha.test", "maintenance_planner")
    stores = make_member(org_a, "rt_stores2@alpha.test", "stores_manager")
    asset = make_asset(org_a, site_a1, "RT-LST-01")
    pm_services.create_plan(org_a, asset=asset, name="Monthly Filter Check", actor=planner.user)
    wh = inv_services.create_warehouse(org_a, site=site_a1, code="RT-WH", name="RT Store", actor=stores.user)
    part = inv_services.create_part(org_a, part_number="RT-PRT", name="Filter Cartridge", actor=stores.user)
    inv_services.receive(wh, part, Decimal("10"), actor=stores.user)

    client.force_login(planner.user)
    _set_session(client, org_a, planner)
    with CaptureQueriesContext(connection) as ctx_plans:
        rp = client.get("/app/maintenance/plans/")
    assert rp.status_code == 200
    assert "Monthly Filter Check" in rp.content.decode()
    assert sum(1 for q in ctx_plans if "maintenance_maintenanceplan" in q["sql"] and "COUNT" in q["sql"]) <= 1

    with CaptureQueriesContext(connection) as ctx_wo:
        rwo = client.get("/app/work-orders/?status=SUPERVISOR_REVIEW")
    assert rwo.status_code == 200
    assert sum(1 for q in ctx_wo if "COUNT(*)" in q["sql"]) == 0

    client.force_login(stores.user)
    _set_session(client, org_a, stores)
    with CaptureQueriesContext(connection) as ctx_stock:
        rs = client.get("/app/inventory/stock/")
    assert rs.status_code == 200
    assert "RT-PRT" in rs.content.decode()
    assert sum(1 for q in ctx_stock if "inventory_stockbalance" in q["sql"] and "COUNT" in q["sql"]) <= 1


def test_retest_convert_to_work_order_and_start_work_reduced_roundtrips(
    org_a, site_a1, make_asset, make_member
):
    """RT-10: Converting SR->WO and starting work preserve side effects within lean SQL query budgets."""
    ops = make_member(org_a, "rt_ops10@alpha.test", "operations_manager")
    planner = make_member(org_a, "rt_plan10@alpha.test", "maintenance_planner")
    tech = make_member(org_a, "rt_tech10@alpha.test", "technician")
    asset = make_asset(org_a, site_a1, "RT-WF-01")

    sr = incident_services.create_request(
        org_a, asset=asset, reporter=ops, actor=ops.user,
        title="Gearbox vibration spike", description="Sustained high RMS reading on gearbox",
        severity="HIGH", service_impact="DEGRADED",
    )
    incident_services.transition(sr, action="triage", actor=ops.user)
    incident_services.transition(sr, action="approve", actor=ops.user)

    with CaptureQueriesContext(connection) as ctx_conv:
        wo = incident_services.create_work_order_for_request(sr, actor=planner.user, membership=planner)
    assert len(ctx_conv) <= 46, f"convert_to_work_order ran {len(ctx_conv)} queries"

    t0 = timezone.now() + timedelta(days=3)
    wo = wo_services.plan_work_order(
        wo, membership=planner, actor=planner.user,
        planned_start=t0, planned_end=t0 + timedelta(hours=2),
        due_at=t0 + timedelta(days=1), estimated_hours=Decimal("1.0"),
        work_type="CORRECTIVE", priority="HIGH",
    )
    wo = wo_services.assign_work_order(wo, membership=planner, actor=planner.user, assignee_id=tech.pk)
    wo = wo_services.dispatch_work_order(wo, membership=planner, actor=planner.user)

    with CaptureQueriesContext(connection) as ctx_start:
        wo = wo_services.start_work_order(wo, membership=tech, actor=tech.user)
    assert len(ctx_start) <= 38, f"start_work_order ran {len(ctx_start)} queries"

    sr.refresh_from_db()
    asset.refresh_from_db()
    assert wo.status == "IN_PROGRESS"
    assert sr.status == "IN_SERVICE"
    assert asset.status == asset_services.Asset.Status.UNDER_MAINTENANCE
