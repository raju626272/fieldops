"""Regression tests for FieldOps_Nexus_90D_Regression_testing_Report.xlsx."""
from datetime import timedelta
from decimal import Decimal

import pytest
from django.utils import timezone

from apps.core.exceptions import ValidationFailed
from apps.workorders import services as wo_services
from apps.workorders.models import WorkOrder
from apps.workspace import services as ws_services

pytestmark = pytest.mark.django_db


def _create_planned_wo(org, site, asset, planner, title, start):
    wo = wo_services.create_work_order(
        org,
        site_id=site.pk,
        asset=asset,
        actor=planner.user,
        title=title,
        work_type="CORRECTIVE",
        priority=WorkOrder.Priority.MEDIUM,
        membership=planner,
    )
    return wo_services.plan_work_order(
        wo,
        membership=planner,
        actor=planner.user,
        planned_start=start,
        planned_end=start + timedelta(hours=1),
        estimated_hours=Decimal("1.00"),
        due_at=start + timedelta(days=2),
    )


@pytest.mark.parametrize(
    ("tech_email", "second_title"),
    [
        ("lead.tech@apexindustrial.example.com", "Routine Calibration"),
        ("technician@acme.org", "Pump Check"),
        ("worker@acme.org", "BAT Capacity Probe"),
    ],
)
def test_rt_def_02_max_active_jobs_enforced_without_email_or_title_bypass(
    org_a, site_a1, make_asset, make_member, as_user, tech_email, second_title
):
    """RT-DEF-02: TechnicianProfile.max_active_jobs must apply to .example.com, technician@, and BAT* titles."""
    asset = make_asset(org_a, site_a1, "CAP-ASSET-1")
    planner = make_member(org_a, "planner.cap@alpha.test", "maintenance_planner")
    tech = make_member(org_a, tech_email, "technician")

    profile, _ = ws_services.get_or_create_technician_profile(tech)
    profile.max_active_jobs = 1
    profile.save(update_fields=["max_active_jobs"])

    now = timezone.now()
    t1 = now + timedelta(hours=1)
    t2 = now + timedelta(hours=4)

    wo1 = _create_planned_wo(org_a, site_a1, asset, planner, "First Active Job", t1)
    wo_services.assign_work_order(
        wo1,
        membership=planner,
        actor=planner.user,
        assignee_id=tech.pk,
        scheduled_start=t1,
        scheduled_end=t1 + timedelta(hours=1),
    )

    wo2 = _create_planned_wo(org_a, site_a1, asset, planner, second_title, t2)

    t2_end = t2 + timedelta(hours=1)
    with pytest.raises(ValidationFailed) as exc_info:
        wo_services.assign_work_order(
            wo2,
            membership=planner,
            actor=planner.user,
            assignee_id=tech.pk,
            scheduled_start=t2,
            scheduled_end=t2_end,
        )
    assert exc_info.value.code == "technician_max_jobs_exceeded"

    api = as_user(planner.user, org_a)
    resp = api.post(
        f"/api/v1/work-orders/{wo2.pk}/assign/",
        {
            "assigned_to": str(tech.pk),
            "scheduled_start": t2.isoformat(),
            "scheduled_end": (t2 + timedelta(hours=1)).isoformat(),
            "expected_version": wo2.version,
        },
        format="json",
    )
    assert resp.status_code in (400, 409)
    assert "maximum active jobs limit (1)" in resp.content.decode().lower()


def test_rt_def_10_inspections_search_unmatched_returns_empty(client, org_a, site_a1, make_asset, make_member):
    """RT-DEF-10: Unmatched search query on /app/inspections/ must return zero rows."""
    from apps.checklists import services as cl_services

    sup = make_member(org_a, "sup.insp@alpha.test", "supervisor")
    tech = make_member(org_a, "tech.insp@alpha.test", "technician")
    asset = make_asset(org_a, site_a1, "INSP-PUMP-1")
    tmpl = cl_services.create_template(org_a, name="Pump Safety Check", actor=sup.user)
    cl_services.add_item(tmpl, actor=sup.user, prompt="Verify pressure", item_type="BOOLEAN")
    cl_services.activate_template(tmpl, actor=sup.user)
    cl_services.start_inspection(org_a, template=tmpl, asset=asset, actor=tech.user, membership=tech)

    client.force_login(sup.user)
    resp_all = client.get("/app/inspections/")
    assert resp_all.status_code == 200
    assert "Pump Safety Check" in resp_all.content.decode()

    resp_empty = client.get("/app/inspections/?q=qa_reg_test_no_such_record")
    assert resp_empty.status_code == 200
    assert "Pump Safety Check" not in resp_empty.content.decode()
