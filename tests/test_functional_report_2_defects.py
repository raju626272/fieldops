"""Regression tests covering functional defect fixes across work orders, inventory, SLA, audit, and workspace."""
from datetime import timedelta
from pathlib import Path

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.incidents.models import ServiceRequest
from apps.inventory.models import Part
from apps.sla.models import SLAProfile
from apps.workorders import services as wo_services
from apps.workorders.forms import EditWorkOrderForm, PlanForm
from apps.workorders.models import WorkOrder
from apps.workspace.forms import ShiftForm
from apps.workspace.models import Shift

pytestmark = pytest.mark.django_db


def _login_org_session(client, user, org):
    client.force_login(user)
    session = client.session
    session["active_org_id"] = str(org.pk)
    session["organization_id"] = str(org.pk)
    session.save()


def test_incident_work_order_can_be_planned_and_edited_for_future_date(p3):
    """DEF-003: Maintenance planners can schedule incident-linked work orders on future dates."""
    org, site, asset, planner = p3["org"], p3["site"], p3["asset"], p3["planner"]
    inc = ServiceRequest.objects.create(
        organization=org,
        site=site,
        asset=asset,
        number="INC-FUT-1",
        title="Pump vibration alert",
        kind=ServiceRequest.Kind.INCIDENT,
        severity=ServiceRequest.Severity.HIGH,
        status=ServiceRequest.Status.APPROVED,
        occurred_at=timezone.now(),
        reported_by=planner,
    )
    wo = wo_services.create_work_order(
        org,
        site=site,
        asset=asset,
        source_request=inc,
        title="Schedule bearing replacement",
        membership=planner,
        actor=planner.user,
    )
    future_start = (timezone.now() + timedelta(days=2)).replace(second=0, microsecond=0)
    future_end = future_start + timedelta(hours=2)
    payload = {
        "work_type": WorkOrder.WorkType.CORRECTIVE,
        "priority": WorkOrder.Priority.HIGH,
        "planned_start": timezone.localtime(future_start).strftime("%Y-%m-%dT%H:%M"),
        "planned_end": timezone.localtime(future_end).strftime("%Y-%m-%dT%H:%M"),
        "due_at": timezone.localtime(future_end).strftime("%Y-%m-%dT%H:%M"),
        "estimated_hours": "2.00",
    }

    plan_form = PlanForm(payload, work_order=wo)
    assert plan_form.is_valid(), plan_form.errors

    edit_form = EditWorkOrderForm(
        {
            **payload,
            "site": str(site.pk),
            "asset": str(asset.pk),
            "title": wo.title,
        },
        membership=planner,
        work_order=wo,
    )
    assert edit_form.is_valid(), edit_form.errors

    past_start = (timezone.now() - timedelta(days=2)).replace(second=0, microsecond=0)
    past_end = past_start + timedelta(hours=2)
    past_form = PlanForm(
        {
            **payload,
            "planned_start": timezone.localtime(past_start).strftime("%Y-%m-%dT%H:%M"),
            "planned_end": timezone.localtime(past_end).strftime("%Y-%m-%dT%H:%M"),
            "due_at": timezone.localtime(past_end).strftime("%Y-%m-%dT%H:%M"),
        },
        work_order=wo,
    )
    assert not past_form.is_valid()
    assert "planned_start" in past_form.errors

    js_source = (Path(__file__).resolve().parent.parent / "src/static/js/workorder-date-validation.js").read_text(
        encoding="utf-8"
    )
    assert "Planned start date must be today or the incident logged date." not in js_source
    assert "startDate < today && startDate !== incidentDate" in js_source


def test_part_creation_page_accepts_alphanumeric_units_in_ui_and_js(client, owner_a, org_a):
    """DEF-004: /app/inventory/parts/new/ removes stale digit-only JS and saves unit 'pcs'."""
    _login_org_session(client, owner_a, org_a)
    res_get = client.get("/app/inventory/parts/new/")
    assert res_get.status_code == 200
    html = res_get.content.decode("utf-8")
    assert "Unit must contain only numbers and cannot contain letters." not in html
    assert 'placeholder="e.g. pcs"' in html

    res_post = client.post(
        "/app/inventory/parts/new/",
        {
            "part_number": "FT-PCS-200",
            "name": "Bronze Bushing",
            "unit": "pcs",
            "min_stock": "2",
            "max_stock": "20",
            "reorder_quantity": "5",
        },
    )
    assert res_post.status_code == 302
    assert Part.objects.filter(organization=org_a, part_number="FT-PCS-200", unit="pcs").exists()


def test_sla_profile_zero_and_negative_targets_render_validation_messages(client, sla_):
    """DEF-005: Submitting zero/negative SLA target values is rejected with visible inline and banner errors."""
    org = sla_["org"]
    sm_user = sla_["sm"].user if "sm" in sla_ else sla_["ops"].user
    if "sm" not in sla_:
        from apps.rbac import services as rbac_services

        sm_m = sla_["ops"]
        rbac_services.set_membership_roles(
            sm_m,
            [rbac_services.system_role_by_key(org, "service_manager")],
            actor=None,
            system=True,
        )
    _login_org_session(client, sm_user, org)

    before_count = SLAProfile.objects.for_organization(org).count()
    res = client.post(
        reverse("sla:profile_new"),
        {
            "name": "Invalid Zero Neg SLA",
            "applies_to": "WORK_ORDER",
            "priority": "URGENT",
            "response_target": "0",
            "resolution_target": "-5",
            "warning_alert": "80",
            "is_active": "on",
        },
    )
    assert res.status_code == 400
    assert SLAProfile.objects.for_organization(org).count() == before_count

    html = res.content.decode("utf-8")
    assert "Response Target must be between 1 minute and one year." in html
    assert "Resolution Target must be between 1 minute and one year." in html
    assert "invalid-feedback d-block" in html

    # Also verify edit view rejects invalid SLA duration with visible alert message
    profile = SLAProfile.objects.for_organization(org).first()
    res_edit = client.post(
        reverse("sla:profile_edit", args=[profile.pk]),
        {
            "name": profile.name,
            "applies_to": profile.applies_to,
            "priority": "HIGH",
            "response_target": "0",
            "resolution_target": "-5",
            "warning_alert": "80",
        },
    )
    assert res_edit.status_code == 400
    assert "Response Target must be between 1 minute and one year." in res_edit.content.decode("utf-8")


def test_audit_filters_expose_apply_submit_control_and_dropdown_autosubmit(client, owner_a, org_a):
    """DEF-006: /app/audit/ renders an explicit Apply submit button, filters results, and wires dropdown auto-submit."""
    from apps.audit import services as audit_services

    audit_services.record(
        "qa.search.hit",
        actor=owner_a,
        organization=org_a,
        target_repr="QAFT_AUDIT_MATCH_TOKEN",
    )
    _login_org_session(client, owner_a, org_a)
    res = client.get(reverse("audit:list"))
    assert res.status_code == 200
    html = res.content.decode("utf-8")
    assert 'id="audit-filters"' in html
    assert 'type="submit"' in html
    assert ">Apply<" in html

    res_hit = client.get(reverse("audit:list"), {"q": "QAFT_AUDIT_MATCH_TOKEN"})
    assert res_hit.status_code == 200
    assert "QAFT_AUDIT_MATCH_TOKEN" in res_hit.content.decode("utf-8")

    res_miss = client.get(reverse("audit:list"), {"q": "qa_func_test_no_such_record"})
    assert res_miss.status_code == 200
    assert "QAFT_AUDIT_MATCH_TOKEN" not in res_miss.content.decode("utf-8")

    app_js = (Path(__file__).resolve().parent.parent / "src/static/js/app.js").read_text(encoding="utf-8")
    assert "#audit-filters select" in app_js


def test_shift_create_succeeds_for_same_org_site_and_blocks_cross_org_site(client, owner_a, org_a, site_a1, site_b1):
    """DEF-007: Site-scoped shifts save cleanly for own-org sites while rejecting cross-org sites."""
    form_valid = ShiftForm(
        data={
            "code": "SITE-DAY-1",
            "name": "Plant Day Shift",
            "start_time": "09:00",
            "end_time": "17:00",
            "days": ["0", "1", "2", "3", "4"],
            "site": str(site_a1.pk),
            "is_active": "on",
        },
        org=org_a,
    )
    assert form_valid.is_valid(), form_valid.errors

    form_cross_org = ShiftForm(
        data={
            "code": "BAD-SITE-1",
            "name": "Cross Org Shift",
            "start_time": "09:00",
            "end_time": "17:00",
            "days": ["0", "1", "2"],
            "site": str(site_b1.pk),
        },
        org=org_a,
    )
    assert not form_cross_org.is_valid()
    assert "site" in form_cross_org.errors

    _login_org_session(client, owner_a, org_a)
    res = client.post(
        "/app/workspace/shifts/new/",
        {
            "code": "SITE-UI-911",
            "name": "Own Site Shift",
            "start_time": "09:00",
            "end_time": "17:00",
            "days": ["0", "1", "2", "3", "4"],
            "site": str(site_a1.pk),
            "is_active": "on",
        },
    )
    assert res.status_code == 302
    created = Shift.objects.filter(organization=org_a, code="SITE-UI-911").first()
    assert created is not None
    assert created.site_id == site_a1.pk
