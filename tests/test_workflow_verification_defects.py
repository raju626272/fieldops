"""Regression tests verifying all 11 open defects from FieldOps_Nexus_90_Days_Workflow_Verification.xlsx."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.assets import services as asset_services
from apps.audit import services as audit_services
from apps.identification import selectors as id_selectors
from apps.incidents import services as incident_services
from apps.incidents.models import ServiceRequestComment
from apps.inventory import services as inv_services
from apps.maintenance import services as pm_services
from apps.maintenance.models import MaintenancePlan, MaintenanceSchedule
from apps.portal.models import PortalAccount
from apps.sites.forms import SiteForm
from apps.sites.models import Site
from apps.sla.models import SLAProfile
from apps.workorders import services as wo_services
from apps.workorders.forms import AssignForm
from apps.workorders.models import WorkOrder

pytestmark = pytest.mark.django_db


def _set_session_org(client, org, membership):
    session = client.session
    session["organization_id"] = str(org.pk)
    session["membership_id"] = str(membership.pk)
    session.save()


def test_def001_booked_eligible_technician_remains_selectable_in_assign_and_reassign_ui(
    client, org_a, site_a1, make_asset, make_member
):
    """DEF-001: Eligible technician with overlapping active jobs still appears in GET assign/reassign picker."""
    asset = make_asset(org_a, site_a1, "WF-AST-01")
    planner = make_member(org_a, "wf_planner@alpha.test", "maintenance_planner")
    tech = make_member(org_a, "wf_leadtech@alpha.test", "technician")
    tech.user.full_name = "Kasun Perera"
    tech.user.save(update_fields=["full_name"])

    t0 = timezone.now() + timedelta(days=2)
    wo1 = wo_services.create_work_order(
        org_a, site_id=site_a1.pk, asset=asset, title="Existing Active WO",
        work_type="CORRECTIVE", priority="HIGH", actor=planner.user, membership=planner,
    )
    wo1 = wo_services.plan_work_order(
        wo1, membership=planner, actor=planner.user,
        planned_start=t0, planned_end=t0 + timedelta(hours=2),
        due_at=t0 + timedelta(days=1), estimated_hours=Decimal("1.0"),
    )
    wo_services.assign_work_order(wo1, membership=planner, actor=planner.user, assignee_id=tech.pk)

    wo2 = wo_services.create_work_order(
        org_a, site_id=site_a1.pk, asset=asset, title="New Planned WO",
        work_type="CORRECTIVE", priority="MEDIUM", actor=planner.user, membership=planner,
    )
    wo2 = wo_services.plan_work_order(
        wo2, membership=planner, actor=planner.user,
        planned_start=t0, planned_end=t0 + timedelta(hours=2),
        due_at=t0 + timedelta(days=1), estimated_hours=Decimal("1.0"),
    )

    unbound_form = AssignForm(membership=planner, site=site_a1, work_order=wo2)
    assert tech in unbound_form.fields["assigned_to"].queryset

    client.force_login(planner.user)
    _set_session_org(client, org_a, planner)
    resp = client.get(f"/app/work-orders/{wo2.pk}/assign/")
    assert resp.status_code == 200
    assert "Kasun Perera" in resp.content.decode()


def test_def003_scan_view_parses_full_url_and_rejects_path_junk_without_500(
    client, org_a, site_a1, make_asset, owner_a
):
    """DEF-003: POST /app/scan/ handles full QR URLs and slash/path inputs without HTTP 500."""
    asset = make_asset(org_a, site_a1, "WF-SCAN-01")
    qr = id_selectors.active_for_asset(org_a, asset)["QR"]

    client.force_login(owner_a)
    r_full = client.post("/app/scan/", {"token": f"https://fieldops-9j45.onrender.com/app/s/{qr.token}/"})
    assert r_full.status_code == 302
    assert qr.token in r_full.url

    for bad_input in ("/", "a/b/c", "../../admin", "https://example.com/"):
        r_bad = client.post("/app/scan/", {"token": bad_input}, follow=True)
        assert r_bad.status_code == 404, f"Unexpected status {r_bad.status_code} for {bad_input!r}"


def test_def004_audit_trail_renders_utc_under_utc_header_even_when_local_tz_active(
    client, org_a, site_a1, owner_a, monkeypatch
):
    """DEF-004: Audit list and detail views render UTC timestamps under Timestamp (UTC) even in IST (+05:30)."""
    utc_dt = datetime(2026, 12, 21, 5, 25, 3, tzinfo=UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: utc_dt)
    entry = audit_services.record(
        "workflow.test_utc",
        actor=owner_a,
        organization=org_a,
        target=site_a1,
        metadata={"check": "utc"},
    )

    client.force_login(owner_a)
    timezone.activate("Asia/Kolkata")
    try:
        r_list = client.get("/app/audit/")
        assert r_list.status_code == 200
        body_list = r_list.content.decode()
        assert "Timestamp (UTC)" in body_list
        assert "05:25:03 UTC" in body_list
        assert "10:55:03 UTC" not in body_list

        r_detail = client.get(f"/app/audit/{entry.pk}/")
        assert r_detail.status_code == 200
        body_detail = r_detail.content.decode()
        assert "Timestamp (UTC)" in body_detail
        assert "05:25:03 UTC" in body_detail
        assert "10:55:03 UTC" not in body_detail
    finally:
        timezone.deactivate()


def test_def005_portal_resolved_request_before_supervisor_review_hides_premature_confirm_copy(
    client, org_a, site_a1, make_asset, make_member
):
    """DEF-005: When SR is RESOLVED before supervisor approval, portal does not claim supervisor review approved."""
    asset = make_asset(org_a, site_a1, "WF-PORTAL-01")
    client_m = make_member(org_a, "wf_client@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org_a, membership=client_m, company_name="Client Co", is_enabled=True, auto_grant_assets=True,
    )
    planner = make_member(org_a, "wf_plan5@alpha.test", "maintenance_planner")
    ops = make_member(org_a, "wf_ops5@alpha.test", "operations_manager")

    sr = incident_services.create_request(
        org_a, asset=asset, reporter=client_m, actor=client_m.user,
        title="Pump valve leaking", description="Steady drip at manifold",
        severity="MEDIUM", service_impact="NONE",
    )
    sr = incident_services.transition(sr, action="triage", actor=ops.user)
    sr = incident_services.transition(sr, action="approve", actor=ops.user)
    wo = incident_services.create_work_order_for_request(sr, actor=planner.user, membership=planner)
    # Force SR to RESOLVED while WO is only COMPLETED (awaiting supervisor review)
    WorkOrder.objects.filter(pk=wo.pk).update(status=WorkOrder.Status.COMPLETED)
    sr.status = "RESOLVED"
    sr.save(update_fields=["status"])

    client.force_login(client_m.user)
    _set_session_org(client, org_a, client_m)
    resp = client.get(f"/app/portal/requests/{sr.pk}/")
    assert resp.status_code == 200
    html = resp.content.decode()
    assert "supervisor review has been approved" not in html
    assert "Action Required: Confirm Service Completion" not in html
    assert "Pending Supervisor Review" in html


def test_def006_pm_schedule_form_rejects_past_start_date(client, org_a, site_a1, make_asset, make_member):
    """DEF-006: Creating a new PM time schedule with a past start_date is rejected with a clear field error."""
    asset = make_asset(org_a, site_a1, "WF-PM-01")
    planner = make_member(org_a, "wf_pm_planner@alpha.test", "maintenance_planner")
    plan = pm_services.create_plan(org_a, asset=asset, name="Monthly Compressor Check", actor=planner.user)

    client.force_login(planner.user)
    _set_session_org(client, org_a, planner)
    resp = client.post(
        f"/app/maintenance/plans/{plan.pk}/schedules/new/",
        {
            "trigger_type": "TIME",
            "frequency": "MONTHLY",
            "interval_count": "1",
            "start_date": "2020-01-01",
            "lead_days": "0",
            "window_start_time": "08:00",
            "window_hours": "8",
            "reminder_days": "0",
        },
    )
    assert resp.status_code == 400
    assert "Start date cannot be in the past." in resp.content.decode()
    assert not MaintenanceSchedule.objects.filter(plan=plan).exists()


def test_def007_and_def012_empty_title_and_different_fault_on_same_asset(client, org_a, site_a1, make_asset, make_member):
    """DEF-007 & DEF-012: Empty title shows required error without duplicate check; distinct fault text allowed."""
    asset = make_asset(org_a, site_a1, "WF-INC-01")
    ops = make_member(org_a, "wf_ops7@alpha.test", "operations_manager")
    incident_services.create_request(
        org_a, asset=asset, reporter=ops, actor=ops.user,
        title="Bearing noise on drive end",
        description="High frequency squeal observed during shift check",
        kind="INCIDENT", severity="HIGH", service_impact="DEGRADED",
    )

    client.force_login(ops.user)
    _set_session_org(client, org_a, ops)

    r_get = client.get(f"/app/incidents/new/?asset={asset.pk}")
    assert r_get.status_code == 200
    assert "Possible duplicate found" not in r_get.content.decode()

    # DEF-007: empty title with same text must return 400 field error without duplicate banner text in HTML
    r_empty = client.post(
        f"/app/incidents/new/?asset={asset.pk}",
        {
            "asset": str(asset.pk),
            "kind": "INCIDENT",
            "title": "",
            "description": "High frequency squeal observed during shift check",
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
    )
    assert r_empty.status_code == 400
    html_empty = r_empty.content.decode()
    assert "This field is required" in html_empty
    assert "Possible duplicate found" not in html_empty
    dup_section = html_empty.split('id="duplicateAlert"', 1)[0].rsplit("<section", 1)[-1]
    assert "d-none" in dup_section

    # DEF-012: second open incident with different title ('hydraulic leak') and explicit 'Different ...'
    # fault must both be allowed even with shared/generic description text
    r_diff = client.post(
        f"/app/incidents/new/?asset={asset.pk}",
        {
            "asset": str(asset.pk),
            "kind": "INCIDENT",
            "title": "Hydraulic leak",
            "description": "Observed during shift check",
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
    )
    assert r_diff.status_code == 302

    # Live duplicate check returns alert_heading only when a match exists
    chk_match = client.get(
        f"/app/incidents/check-duplicate/?asset={asset.pk}&kind=INCIDENT&title=Hydraulic+leak"
        "&description=Observed+during+shift+check"
    )
    assert chk_match.status_code == 200
    assert chk_match.json()["duplicate_found"] is True
    assert chk_match.json()["alert_heading"] == "Possible duplicate found"

    chk_clear = client.get(
        f"/app/incidents/check-duplicate/?asset={asset.pk}&kind=INCIDENT&title=Different+hydraulic+leak"
        "&description=Observed+during+shift+check"
    )
    assert chk_clear.status_code == 200
    assert chk_clear.json()["duplicate_found"] is False
    assert "alert_heading" not in chk_clear.json()

    r_contrast = client.post(
        f"/app/incidents/new/?asset={asset.pk}",
        {
            "asset": str(asset.pk),
            "kind": "INCIDENT",
            "title": "Different hydraulic leak",
            "description": "Observed during shift check",
            "severity": "MEDIUM",
            "service_impact": "NONE",
        },
    )
    assert r_contrast.status_code == 302


def test_def008_alphanumeric_asset_name_and_reasons_allowed_while_pure_digits_blocked(
    client, org_a, site_a1, make_category, make_member
):
    """DEF-008: Alphanumeric names ('Retest Pump 42') and reasons ('Outdated 2024') succeed; pure digits blocked."""
    cat = make_category(org_a, "Rotors")
    mgr = make_member(org_a, "wf_astmgr@alpha.test", "asset_manager")

    client.force_login(mgr.user)
    _set_session_org(client, org_a, mgr)
    r_create = client.post(
        "/app/assets/new/",
        {
            "asset_tag": "RT-PUMP-42",
            "name": "Retest Pump 42",
            "category": str(cat.pk),
            "site": str(site_a1.pk),
            "manufacturer": "Siemens",
            "model": "S42",
            "serial_number": "SN-RT-42",
            "purchase_date": "2026-01-01",
            "commission_date": "2026-01-10",
            "owner": str(mgr.pk),
            "warranty_ref": "WAR-2026",
        },
    )
    assert r_create.status_code == 302
    created = asset_services.Asset.objects.get(organization=org_a, asset_tag="RT-PUMP-42")
    assert created.name == "Retest Pump 42"

    r_bad_status = client.post(
        f"/app/assets/{created.pk}/transition/start_maintenance/",
        {"reason": "546556"},
        follow=True,
    )
    assert r_bad_status.status_code == 200
    created.refresh_from_db()
    assert created.status == "ACTIVE"

    r_ok_status = client.post(
        f"/app/assets/{created.pk}/transition/start_maintenance/",
        {"reason": "Inspection cycle 2 maintenance"},
        follow=True,
    )
    assert r_ok_status.status_code == 200
    created.refresh_from_db()
    assert created.status == "UNDER_MAINTENANCE"


def test_def010_site_rejects_invalid_iso_country_code_zz(client, as_user, org_a, owner_a):
    """DEF-010: Invalid 2-letter placeholder country 'ZZ' is rejected in form, UI view, and API."""
    form = SiteForm(data={
        "code": "SITE-ZZ",
        "name": "Invalid Country Site",
        "country": "ZZ",
        "state_region": "State",
        "city": "City",
        "postal_code": "12345",
        "timezone": "UTC",
    })
    assert not form.is_valid()
    assert "country" in form.errors

    client.force_login(owner_a)
    r_ui = client.post("/app/sites/new/", {
        "code": "RT843384",
        "name": "Retest Country ZZ",
        "country": "ZZ",
        "state_region": "State",
        "city": "City",
        "postal_code": "12345",
        "timezone": "UTC",
    })
    assert r_ui.status_code == 400
    assert not Site.objects.filter(organization=org_a, code="RT843384").exists()

    api_client = as_user(owner_a, org_a)
    r_api = api_client.post("/api/v1/sites/", {
        "code": "RT843385",
        "name": "API Country ZZ",
        "country": "ZZ",
        "state_region": "State",
        "city": "City",
        "postal_code": "12345",
        "timezone": "UTC",
    }, format="json")
    assert r_api.status_code == 400
    assert "country" in r_api.json()["error"]["details"]["fields"]


def test_def011_html_tags_rejected_consistently_across_pm_inventory_reject_and_portal_comment(
    client, org_a, site_a1, make_asset, make_member
):
    """DEF-011: HTML/script tags rejected in PM plan name, stock reference, SR rejection reason, and portal comment."""
    asset = make_asset(org_a, site_a1, "WF-HTML-01")
    planner = make_member(org_a, "wf_plan11@alpha.test", "maintenance_planner")
    stores = make_member(org_a, "wf_stores11@alpha.test", "stores_manager")
    ops = make_member(org_a, "wf_ops11@alpha.test", "operations_manager")
    client_m = make_member(org_a, "wf_client11@alpha.test", "client_requester")
    PortalAccount.objects.create(
        organization=org_a, membership=client_m, company_name="Client 11", is_enabled=True, auto_grant_assets=True,
    )

    # 1. PM plan name
    client.force_login(planner.user)
    _set_session_org(client, org_a, planner)
    r_pm = client.post("/app/maintenance/plans/new/", {
        "asset": str(asset.pk),
        "name": "<script>x</script> Pump Plan",
        "priority": "MEDIUM",
    })
    assert r_pm.status_code == 400
    assert not MaintenancePlan.objects.filter(organization=org_a, name__icontains="<script>").exists()

    # 2. Stock receipt reference
    wh = inv_services.create_warehouse(org_a, site=site_a1, code="WH-11", name="Store 11", actor=stores.user)
    part = inv_services.create_part(org_a, part_number="PRT-11", name="Seal Eleven", actor=stores.user)
    client.force_login(stores.user)
    _set_session_org(client, org_a, stores)
    r_recv = client.post("/app/inventory/stock/receive/", {
        "warehouse": str(wh.pk),
        "part": str(part.pk),
        "quantity": "5",
        "reference": "<script>x</script>",
    })
    assert r_recv.status_code == 400

    # 3. SR rejection reason
    sr = incident_services.create_request(
        org_a, asset=asset, reporter=client_m, actor=client_m.user,
        title="Valve vibration", description="Excessive chatter on startup",
    )
    sr = incident_services.transition(sr, action="triage", actor=ops.user)
    client.force_login(ops.user)
    _set_session_org(client, org_a, ops)
    r_rej = client.post(f"/app/incidents/{sr.pk}/transition/reject/", {"reason": "<script>xss</script>"})
    assert r_rej.status_code == 302
    sr.refresh_from_db()
    assert sr.status == "TRIAGED"

    # 4. Portal comment
    client.force_login(client_m.user)
    _set_session_org(client, org_a, client_m)
    r_cmt = client.post(f"/app/portal/requests/{sr.pk}/comments/", {"body": "<script>alert(1)</script>"})
    assert r_cmt.status_code == 302
    assert not ServiceRequestComment.objects.filter(request=sr, body__icontains="script").exists()


def test_def013_sla_allows_separate_high_and_critical_profiles_for_same_site(
    client, org_a, site_a1, make_member
):
    """DEF-013: Active CRITICAL SLA profile can be created alongside existing active HIGH SLA profile on same site."""
    sla_mgr = make_member(org_a, "wf_slamgr@alpha.test", "service_manager")
    client.force_login(sla_mgr.user)
    _set_session_org(client, org_a, sla_mgr)

    r_high = client.post("/app/sla/profiles/new/", {
        "name": "Site High SLA",
        "applies_to": "REQUEST",
        "site": str(site_a1.pk),
        "priority": "HIGH",
        "response_target": "30 minutes",
        "resolution_target": "240 minutes",
        "warning_alert": "80",
        "action": "activate",
    })
    assert r_high.status_code == 302
    assert SLAProfile.objects.filter(organization=org_a, name="Site High SLA", is_active=True).exists()

    # Creating CRITICAL profile at the same site must succeed
    r_crit = client.post("/app/sla/profiles/new/", {
        "name": "Site Critical SLA",
        "applies_to": "REQUEST",
        "site": str(site_a1.pk),
        "priority": "CRITICAL",
        "response_target": "15 minutes",
        "resolution_target": "120 minutes",
        "warning_alert": "80",
        "action": "activate",
    })
    assert r_crit.status_code == 302
    assert SLAProfile.objects.filter(organization=org_a, name="Site Critical SLA", is_active=True).exists()

    # Duplicate active HIGH profile at the same site must still be rejected
    r_dup_high = client.post("/app/sla/profiles/new/", {
        "name": "Duplicate Site High SLA",
        "applies_to": "REQUEST",
        "site": str(site_a1.pk),
        "priority": "HIGH",
        "response_target": "20 minutes",
        "resolution_target": "180 minutes",
        "warning_alert": "80",
        "action": "activate",
    })
    assert r_dup_high.status_code == 400
    assert "already covers" in r_dup_high.content.decode()
