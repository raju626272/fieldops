"""Regression tests for all 9 distinct defects reported in FieldOps_Nexus_90D_Automation_E2E_testing_Report.xlsx."""
import mimetypes
from datetime import timedelta
from pathlib import Path

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.checklists import services as cl_services
from apps.incidents import services as incident_services
from apps.inventory.models import Part
from apps.sla import services as sla_services
from apps.sla.forms import TargetForm
from apps.sla.models import SLAProfile, SLATracking
from apps.workorders import services as wo_services
from apps.workorders.forms import EditWorkOrderForm, PlanForm
from apps.workorders.models import WorkOrder
from tests.phase3_support import good_answers, make_template, wo_in_progress

pytestmark = pytest.mark.django_db

STATIC_ROOT = Path(__file__).resolve().parent.parent / "src" / "static"


def _serve_local_static(route):
    url = route.request.url
    if "/static/" in url:
        rel = url.split("/static/", 1)[1].split("?", 1)[0]
        target = STATIC_ROOT / rel
        if target.is_file():
            ctype, _ = mimetypes.guess_type(str(target))
            route.fulfill(
                status=200,
                content_type=ctype or "application/octet-stream",
                body=target.read_bytes(),
            )
            return
    route.abort()


# ---------------------------------------------------------------------------
# TC-E2E-0036 / 0362 / 0688 & TC-E2E-0048 / 0374 / 0700: 375px mobile overflow
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["/resources/", "/contact-sales/"])
def test_public_pages_fit_mobile_viewport_without_horizontal_overflow(path):
    c = Client(HTTP_HOST="localhost")
    resp = c.get(path)
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")

    def _route_handler(route):
        url = route.request.url
        if url == f"http://localhost{path}":
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=html)
            return
        _serve_local_static(route)

    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 375, "height": 812})
            page.route("**/*", _route_handler)
            page.goto(f"http://localhost{path}", wait_until="load")
            metrics = page.evaluate(
                "() => ({docWidth: document.documentElement.scrollWidth, innerWidth: window.innerWidth})"
            )
            assert metrics["docWidth"] <= metrics["innerWidth"], (
                f"{path} overflows 375px viewport: scrollWidth={metrics['docWidth']} innerWidth={metrics['innerWidth']}"
            )
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# TC-E2E-1481: [data-confirm] on <form> submits on the FIRST confirmation
# ---------------------------------------------------------------------------


def test_form_data_confirm_submits_on_first_confirmation():
    app_js = (STATIC_ROOT / "js" / "app.js").read_text(encoding="utf-8")
    html = f"""<!doctype html>
<html><body>
  <form id="org-activate-form" method="post" action="/toggle/"
        data-confirm="Re-activate organization 'QA_E2E_TEST_Org'?">
    <button id="btn-activate" type="submit">Activate</button>
  </form>
  <dialog id="fx-confirm">
    <form method="dialog">
      <h3 id="fx-confirm-title"></h3>
      <p id="fx-confirm-text"></p>
      <div id="fx-confirm-type-wrap" hidden>
        <label id="fx-confirm-type-label"></label>
        <input id="fx-confirm-type-input" />
      </div>
      <button id="fx-confirm-cancel" value="cancel">Cancel</button>
      <button id="fx-confirm-ok" value="ok">Confirm</button>
    </form>
  </dialog>
  <script>
    window.__submitCount = 0;
    document.getElementById('org-activate-form').addEventListener('submit', function(e) {{
      e.preventDefault();
      window.__submitCount += 1;
    }});
  </script>
  <script>{app_js}</script>
</body></html>"""

    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            page.set_content(html, wait_until="load")
            page.click("#btn-activate")
            assert page.evaluate("() => document.getElementById('fx-confirm').open") is True
            assert page.evaluate("() => window.__submitCount") == 0

            page.click("#fx-confirm-ok")
            page.wait_for_function("() => !document.getElementById('fx-confirm').open")
            assert page.evaluate("() => window.__submitCount") == 1, (
                "Confirming a <form data-confirm> modal must submit the form on the first confirmation."
            )
        finally:
            browser.close()


# ---------------------------------------------------------------------------
# TC-E2E-1596: Work order from Service Request can be planned for tomorrow
# ---------------------------------------------------------------------------


def test_service_request_work_order_can_be_planned_for_future_date(org_a, site_a1, owner_a, make_asset, make_member):
    planner = make_member(org_a, "planner.sr.future@alpha.test", "maintenance_planner")
    asset = make_asset(org_a, site_a1, "AST-SR-FUT")
    sr = incident_services.create_request(
        org_a,
        asset=asset,
        reporter=planner,
        title="Calibration service request",
        description="Scheduled preventive calibration requested by floor lead.",
        kind="SERVICE_REQUEST",
        severity="MEDIUM",
        actor=owner_a,
    )
    sr = incident_services.transition(sr, action="triage", actor=owner_a)
    sr = incident_services.transition(sr, action="approve", actor=owner_a)
    wo = incident_services.create_work_order_for_request(sr, actor=owner_a, membership=planner)
    assert wo.source_type == WorkOrder.SourceType.REQUEST

    plan_form = PlanForm(work_order=wo)
    wo.status = WorkOrder.Status.PLANNED
    edit_form = EditWorkOrderForm(work_order=wo, membership=planner)
    for f in (plan_form, edit_form):
        attrs = f.fields["planned_start"].widget.attrs
        assert "data-incident-date" not in attrs
        assert "data-incident-datetime" not in attrs
    wo.refresh_from_db()

    ui = Client()
    ui.force_login(planner.user)
    tomorrow = timezone.localtime(timezone.now() + timedelta(days=1)).replace(hour=9, minute=0, second=0, microsecond=0)

    # First verify client-side workorder-date-validation.js accepts tomorrow on the Draft plan screen
    get_resp = ui.get(reverse("workorders:action", args=[wo.pk, "plan"]))
    assert get_resp.status_code == 200
    plan_html = get_resp.content.decode("utf-8")
    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page()
            def _plan_route(route):
                if route.request.url == "http://localhost/app/work-orders/plan/":
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=plan_html)
                    return
                _serve_local_static(route)
            page.route("**/*", _plan_route)
            page.goto("http://localhost/app/work-orders/plan/", wait_until="load")
            page.fill("#id_planned_start", tomorrow.strftime("%Y-%m-%dT%H:%M"))
            page.fill("#id_planned_end", (tomorrow + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"))
            page.fill("#id_due_at", (tomorrow + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"))
            page.fill("#id_estimated_hours", "2.00")
            validity_msg = page.evaluate(
                "() => document.getElementById('id_planned_start').validationMessage"
            )
            assert validity_msg == "", f"Unexpected client validation error on Service Request future date: {validity_msg}"
        finally:
            browser.close()

    resp = ui.post(
        reverse("workorders:action", args=[wo.pk, "plan"]),
        {
            "work_type": WorkOrder.WorkType.CORRECTIVE,
            "priority": WorkOrder.Priority.MEDIUM,
            "planned_start": tomorrow.strftime("%Y-%m-%dT%H:%M"),
            "planned_end": (tomorrow + timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M"),
            "due_at": (tomorrow + timedelta(hours=4)).strftime("%Y-%m-%dT%H:%M"),
            "estimated_hours": "2.00",
        },
    )
    assert resp.status_code == 302


# ---------------------------------------------------------------------------
# TC-E2E-1606: Job page reflects completed checklist immediately
# ---------------------------------------------------------------------------


def test_job_detail_immediately_reflects_completed_checklist(p3):
    tmpl = make_template(p3, activate=True)
    wo = wo_in_progress(p3, work_type="CORRECTIVE")
    wo.checklist_required = True
    wo.checklist_status = WorkOrder.ChecklistStatus.IN_PROGRESS
    wo.save(update_fields=["checklist_required", "checklist_status"])

    insp = cl_services.start_inspection(
        p3["org"], template=tmpl, membership=p3["tech"], actor=p3["tech"].user, work_order=wo
    )
    cl_services.save_responses(insp, good_answers(tmpl), membership=p3["tech"], actor=p3["tech"].user)
    cl_services.complete_inspection(insp, membership=p3["tech"], actor=p3["tech"].user)

    wo.refresh_from_db()
    assert wo.checklist_status == WorkOrder.ChecklistStatus.COMPLETED

    ui = Client()
    ui.force_login(p3["tech"].user)
    resp = ui.get(reverse("workspace:job_detail", args=[wo.pk]))
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert "Checklist: COMPLETED" in body
    assert "Checklist completion is required before this work order can be closed" not in body


# ---------------------------------------------------------------------------
# TC-E2E-1656: Add Part browser form accepts letter units like 'each'
# ---------------------------------------------------------------------------


def test_add_part_browser_form_accepts_unit_with_letters(inv_):
    c = Client()
    c.force_login(inv_["stores"].user)
    r_get = c.get("/app/inventory/parts/new/")
    assert r_get.status_code == 200

    sync_playwright = pytest.importorskip("playwright.sync_api").sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        try:
            page = browser.new_page(viewport={"width": 1280, "height": 800})
            def _part_route(route):
                if route.request.url == "http://localhost/app/inventory/parts/new/":
                    route.fulfill(status=200, content_type="text/html; charset=utf-8", body=r_get.content.decode("utf-8"))
                    return
                _serve_local_static(route)
            page.route("**/*", _part_route)
            page.goto("http://localhost/app/inventory/parts/new/", wait_until="load")
            page.fill("#id_part_number", "PN-EACH-99")
            page.fill("#id_name", "Copper Seal Washer")
            page.fill("#id_unit", "each")
            err_text = page.evaluate(
                """() => {
                    const el = document.getElementById('id_unit');
                    const wrap = el ? (el.closest('.mb-3') || el.parentElement) : null;
                    const err = wrap ? wrap.querySelector('.field-error-message, .invalid-feedback') : null;
                    return err ? err.textContent.trim() : '';
                }"""
            )
            assert err_text == "", f"Add Part form unexpectedly rejected unit='each': {err_text}"
        finally:
            browser.close()

    r_post = c.post(
        "/app/inventory/parts/new/",
        {"part_number": "PN-EACH-99", "name": "Copper Seal Washer", "unit": "each"},
    )
    assert r_post.status_code == 302
    assert Part.objects.filter(organization=inv_["org"], part_number="PN-EACH-99", unit="each").exists()


# ---------------------------------------------------------------------------
# TC-E2E-1775: Invalid SLA target text shows validation errors (not silent)
# ---------------------------------------------------------------------------


def test_sla_profile_create_invalid_targets_show_validation_feedback(org_a, owner_a):
    c = Client()
    c.force_login(owner_a)
    resp = c.post(
        "/app/sla/profiles/new/",
        {
            "name": "Bad Target Profile",
            "applies_to": "REQUEST",
            "priority": "CRITICAL",
            "response_target": "abc",
            "resolution_target": "abc",
            "warning_alert": "80",
            "is_active": "on",
        },
    )
    assert resp.status_code == 400
    assert not SLAProfile.objects.filter(organization=org_a, name="Bad Target Profile").exists()
    body = resp.content.decode("utf-8")
    assert "Response Target" in body or "valid" in body.lower()
    assert "is-invalid" in body


# ---------------------------------------------------------------------------
# TC-E2E-1778: SLA Work Order priority list matches WorkOrder.Priority
# ---------------------------------------------------------------------------


def test_sla_work_order_priority_list_matches_work_order_priorities(org_a, owner_a):
    form = TargetForm(applies_to="WORK_ORDER")
    choice_values = [val for val, _ in form.fields["priority"].widget.choices if val]
    expected_values = [val for val, _ in WorkOrder.Priority.choices]
    assert set(choice_values) == set(expected_values), (
        f"SLA TargetForm work order priorities {choice_values} must match WorkOrder.Priority {expected_values}"
    )
    assert "URGENT" not in choice_values

    c = Client()
    c.force_login(owner_a)
    resp = c.get("/app/sla/profiles/new/")
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert 'value="URGENT"' not in body


# ---------------------------------------------------------------------------
# TC-E2E-1781 & E2E-7: SLA timer starts when draft WO gets priority at planning
# ---------------------------------------------------------------------------


def test_sla_timer_starts_when_draft_work_order_planned_with_priority(org_a, site_a1, owner_a, make_asset, make_member):
    planner = make_member(org_a, "planner.sla.start@alpha.test", "maintenance_planner")
    asset = make_asset(org_a, site_a1, "AST-SLA-PLAN")

    profile = sla_services.create_profile(
        org_a,
        name="WO Critical SLA",
        applies_to=SLAProfile.AppliesTo.WORK_ORDER,
        actor=owner_a,
    )
    sla_services.set_target(
        profile, priority="CRITICAL", response_minutes=15, resolution_minutes=120, warning_percent=80, actor=owner_a
    )

    wo = wo_services.create_work_order(
        org_a,
        site_id=site_a1.pk,
        asset=asset,
        title="Manual pump inspection",
        priority="",
        actor=planner.user,
        membership=planner,
    )
    assert SLATracking.objects.filter(work_order=wo).count() == 0

    start = timezone.now() + timedelta(hours=1)
    wo = wo_services.plan_work_order(
        wo,
        membership=planner,
        actor=planner.user,
        work_type=WorkOrder.WorkType.CORRECTIVE,
        priority=WorkOrder.Priority.CRITICAL,
        planned_start=start,
        planned_end=start + timedelta(hours=2),
        due_at=start + timedelta(hours=4),
        estimated_hours="2.00",
    )

    tracking = SLATracking.objects.filter(work_order=wo).first()
    assert tracking is not None, "SLA tracking must start once a matching priority is set at planning."
    assert tracking.priority == "CRITICAL"
    assert tracking.status == SLATracking.Status.ACTIVE
    assert tracking.response_due_at is not None
    assert tracking.resolution_due_at is not None
