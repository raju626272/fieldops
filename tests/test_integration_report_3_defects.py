"""Regression suite for the 90D Integration Testing Report (2,123 cases; INT-DEF-001 through INT-DEF-009)."""
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.core.exceptions import Conflict
from apps.core.models import IntegrationEvent, WebhookEndpoint
from apps.core.outbox import process_pending_events, publish_integration_event
from apps.inventory import services as inventory_services
from apps.inventory.forms import PartForm
from apps.inventory.models import Part, StockBalance
from apps.portal.models import PortalAssetGrant
from apps.sites.forms import SiteForm
from apps.sites.models import Site
from apps.tenancy.models import Membership, Organization
from apps.workorders import services as wo_services
from apps.workorders.models import WorkOrder

pytestmark = pytest.mark.django_db


def test_int_def_001_part_create_accepts_alphanumeric_unit_and_name(inv_):
    """INT-DEF-001 / INT-DEF-006: Spare part forms & API accept Bearing 6204 with unit EA."""
    org = inv_["org"]
    stores = inv_["stores"]

    form = PartForm(
        data={
            "part_number": "BRG-6204",
            "name": "Bearing 6204",
            "description": "Deep groove ball bearing for main pump shaft.",
            "unit": "EA",
            "min_stock": 2,
            "max_stock": 20,
            "reorder_quantity": 5,
        }
    )
    assert form.is_valid(), form.errors

    ui = Client()
    ui.force_login(stores.user)
    resp = ui.post(
        reverse("inventory:part_new"),
        {
            "part_number": "BRG-6204",
            "name": "Bearing 6204",
            "description": "Deep groove ball bearing",
            "unit": "EA",
            "min_stock": "2",
            "max_stock": "20",
            "reorder_quantity": "5",
        },
    )
    assert resp.status_code == 302
    part = Part.objects.for_organization(org).get(part_number="BRG-6204")
    assert part.name == "Bearing 6204"
    assert part.unit == "EA"


def _start_preventive_wo_with_labor(org, site, asset, planner, tech, title, *, checklist_instance_ref="", offset_hours=1):
    start = timezone.now() + timedelta(hours=offset_hours)
    end = start + timedelta(hours=2)
    wo = wo_services.create_work_order(
        org, site=site, asset=asset, membership=planner, actor=planner.user,
        title=title, work_type=WorkOrder.WorkType.PREVENTIVE,
        checklist_instance_ref=checklist_instance_ref,
    )
    wo = wo_services.plan_work_order(
        wo, membership=planner, actor=planner.user, priority=WorkOrder.Priority.MEDIUM,
        planned_start=start, planned_end=end, due_at=end + timedelta(hours=2), estimated_hours=1,
    )
    wo = wo_services.assign_work_order(wo, membership=planner, actor=planner.user, assignee_id=tech.pk)
    wo = wo_services.dispatch_work_order(wo, membership=planner, actor=planner.user)
    wo = wo_services.start_work_order(wo, membership=tech, actor=tech.user)
    wo_services.record_labor(
        wo, membership=tech, actor=tech.user, work_date=timezone.localdate(), hours="1.00",
        description="Completed pump lubrication and visual check",
    )
    return wo


def test_int_def_002_zero_template_org_completes_work_order_without_softlock(
    org_a, site_a1, make_asset, make_member, owner_a, as_user
):
    """INT-DEF-002 (WAP-022): Orgs with zero M08 checklist templates complete work orders cleanly."""
    asset = make_asset(org_a, site_a1, "INT-002-AST")
    planner = make_member(org_a, "int2-planner@alpha.test", "maintenance_planner")
    tech = make_member(org_a, "int2-tech@alpha.test", "technician")

    wo = _start_preventive_wo_with_labor(org_a, site_a1, asset, planner, tech, "Zero template preventive run")

    tech_api = as_user(tech.user, org_a)
    status_res = tech_api.get(f"/api/v1/work-orders/{wo.pk}/checklist-status/")
    assert status_res.status_code == 200
    assert status_res.data["status"] == "NOT_REQUIRED"
    assert status_res.data["is_valid"] is True

    complete_res = tech_api.post(
        f"/api/v1/work-orders/{wo.pk}/complete/",
        {"resolution_notes": "Completed preventive lubrication without any fault found."},
        format="json",
    )
    assert complete_res.status_code == 200, complete_res.content
    assert complete_res.data["status"] == WorkOrder.Status.COMPLETED

    # UI completion path also succeeds when no ChecklistTemplate exists
    wo_ui = _start_preventive_wo_with_labor(org_a, site_a1, asset, planner, tech, "Zero template UI preventive run")
    ui = Client()
    ui.force_login(tech.user)
    ui_resp = ui.post(
        reverse("workorders:action", kwargs={"pk": wo_ui.pk, "operation": "complete"}),
        {"resolution_notes": "Completed valve pressure check within nominal bounds.", "expected_version": str(wo_ui.version)},
    )
    assert ui_resp.status_code == 302
    wo_ui.refresh_from_db()
    assert wo_ui.status == WorkOrder.Status.COMPLETED

    # An attached unvalidated external checklist reference or required M08 template still blocks completion
    wo_ext = _start_preventive_wo_with_labor(
        org_a, site_a1, asset, planner, tech, "External ref check", checklist_instance_ref="EXT-CHK-99", offset_hours=5
    )
    with pytest.raises(Conflict, match="Checklist completion is required"):
        wo_services.complete_work_order(
            wo_ext, membership=tech, actor=tech.user,
            resolution_notes="Attempt completion while external checklist pending.",
        )

    from apps.checklists import services as cl_services

    req_tmpl = cl_services.create_template(
        org_a, actor=owner_a, name="Compressor Pre-Close", work_type=WorkOrder.WorkType.PREVENTIVE, is_required=True
    )
    cl_services.add_item(req_tmpl, actor=owner_a, prompt="Verify pressure relief valve", item_type="BOOLEAN")
    cl_services.activate_template(req_tmpl, actor=owner_a)

    wo_tmpl = _start_preventive_wo_with_labor(org_a, site_a1, asset, planner, tech, "Template blocked run", offset_hours=9)
    blocked_res = tech_api.post(
        f"/api/v1/work-orders/{wo_tmpl.pk}/complete/",
        {"resolution_notes": "Attempt completion before starting required M08 template."},
        format="json",
    )
    assert blocked_res.status_code == 409
    assert blocked_res.json()["error"]["code"] == "checklist_incomplete"
    assert "Compressor Pre-Close" in blocked_res.json()["error"]["message"]


def test_int_def_003_zero_site_owner_dashboards_empty_state(make_org, as_user):
    """INT-DEF-003 (DSH-011): Owner of a zero-site org renders HTML empty state (200); section REST stays scoped (403)."""
    zero_org = make_org("Zero Site Operations", "owner@zerosite.test")
    zero_owner = Membership.objects.unscoped().get(organization=zero_org, user__email="owner@zerosite.test").user

    ui = Client()
    ui.force_login(zero_owner)
    hub_resp = ui.get(reverse("dashboards:hub"))
    assert hub_resp.status_code == 200
    assert b"No sites configured yet" in hub_resp.content

    home_resp = ui.get(reverse("ui:home"))
    assert home_resp.status_code == 200

    api = as_user(zero_owner, zero_org)
    catalog_resp = api.get("/api/v1/dashboards/")
    assert catalog_resp.status_code == 200
    ops_resp = api.get("/api/v1/dashboards/operations/")
    assert ops_resp.status_code == 403
    assert ops_resp.json()["error"]["code"] == "permission_denied"


def test_int_def_004_platform_org_auto_slug_converts_underscores_to_hyphens(platform_admin, as_user):
    """INT-DEF-004 (TEN-000): Platform org creation auto-slugs underscores to hyphens cleanly."""
    assert Organization.make_slug("__QA_Underscore__Org_1__") == "qa-underscore-org-1"

    api = as_user(platform_admin)
    resp = api.post(
        "/api/v1/platform/organizations/",
        {
            "name": "QA_Underscore_Org",
            "owner_email": "qa-underscore-owner@test.example",
            "owner_name": "QA Underscore Owner",
        },
        format="json",
    )
    assert resp.status_code == 201, resp.content
    assert resp.data["slug"] == "qa-underscore-org"


def test_int_def_005_site_create_api_requires_location_fields_while_patch_allows_partial(org_a, owner_a, as_user):
    """INT-DEF-005 (UIF-100): POST /api/v1/sites/ requires address/city/state/postal/country; PATCH stays partial."""
    api = as_user(owner_a, org_a)

    incomplete = api.post(
        "/api/v1/sites/",
        {"code": "INT-S1", "name": "Plant 2"},
        format="json",
    )
    assert incomplete.status_code == 400
    err = incomplete.json()["error"]
    assert err["code"] == "validation_failed"
    for field in ("country", "state_region", "city", "postal_code"):
        assert field in err["details"]["fields"]

    bad_country = api.post(
        "/api/v1/sites/",
        {
            "code": "INT-S1",
            "name": "Plant 2",
            "city": "Austin",
            "state_region": "TX",
            "postal_code": "78701",
            "country": "USA",
        },
        format="json",
    )
    assert bad_country.status_code == 400
    assert "country" in bad_country.json()["error"]["details"]["fields"]

    created = api.post(
        "/api/v1/sites/",
        {
            "code": "INT-S1",
            "name": "Plant 2",
            "address": "100 Plant Road",
            "city": "Austin",
            "state_region": "TX",
            "postal_code": "78701",
            "country": "US",
        },
        format="json",
    )
    assert created.status_code == 201, created.content
    site_id = created.data["id"]

    patched = api.patch(
        f"/api/v1/sites/{site_id}/",
        {"name": "Plant 2 Expanded"},
        format="json",
    )
    assert patched.status_code == 200, patched.content
    assert patched.data["name"] == "Plant 2 Expanded"
    assert Site.objects.get(pk=site_id).city == "Austin"


def test_int_def_006_site_and_part_validation_allows_alphanumeric_rejects_pure_digits():
    """INT-DEF-006: Site Name and Part Name accept Plant 2 / Bearing 6204 and align JS checks."""
    for valid_site in ("Plant 2", "Bay 14 North", "Substation 3A"):
        f = SiteForm(
            data={
                "code": "PLT-2",
                "name": valid_site,
                "country": "US",
                "state_region": "TX",
                "city": "Austin",
                "postal_code": "78701",
                "address": "200 Industrial Way",
                "timezone": "UTC",
            }
        )
        assert f.is_valid(), f"{valid_site} rejected: {f.errors}"

    for invalid_site in ("12345", "<script>alert(1)</script>"):
        f = SiteForm(
            data={
                "code": "PLT-2",
                "name": invalid_site,
                "country": "US",
                "state_region": "TX",
                "city": "Austin",
                "postal_code": "78701",
                "address": "200 Industrial Way",
                "timezone": "UTC",
            }
        )
        assert not f.is_valid()
        assert "name" in f.errors

    for valid_part in ("Bearing 6204", "Mechanical Seal MK-2", "Pump V2"):
        pf = PartForm(data={"part_number": "BRG-6204", "name": valid_part, "unit": "EA"})
        assert pf.is_valid(), f"{valid_part} rejected: {pf.errors}"

    for invalid_part in ("231115656665654", "<b>Bolt</b>"):
        pf = PartForm(data={"part_number": "BRG-6204", "name": invalid_part, "unit": "EA"})
        assert not pf.is_valid()
        assert "name" in pf.errors

    root = Path(__file__).resolve().parent.parent
    app_js = (root / "src" / "static" / "js" / "app.js").read_text(encoding="utf-8")
    form_html = (root / "src" / "templates" / "ui" / "form_page.html").read_text(encoding="utf-8")
    assert "if (!/[\\p{L}]/u.test(name))" in app_js
    assert "if (!/[\\p{L}]/u.test(val))" in form_html


def test_int_def_007_client_incidents_dashboard_uses_portal_asset_grants(
    org_a, site_a1, make_asset, make_portal_client
):
    """INT-DEF-007 (UIC-111..113): Incidents dashboard recognizes PortalAssetGrant when Asset.owner is unset."""
    asset = make_asset(org_a, site_a1, "CLIENT-PUMP-7")
    assert asset.owner_id is None
    user, membership, account = make_portal_client(org_a, email="portal.grant@acme.test")

    ui = Client()
    ui.force_login(user)

    # Without any grant -> gap banner shown
    no_grant_resp = ui.get(reverse("incidents:dashboard"))
    assert no_grant_resp.status_code == 200
    assert no_grant_resp.context["client_portal_gap"] is True
    assert b"No assigned assets found" in no_grant_resp.content

    # With PortalAssetGrant -> gap cleared and warning suppressed
    PortalAssetGrant.objects.create(organization=org_a, portal_account=account, asset=asset)
    granted_resp = ui.get(reverse("incidents:dashboard"))
    assert granted_resp.status_code == 200
    assert granted_resp.context["client_portal_gap"] is False
    assert b"No assigned assets found" not in granted_resp.content


def test_int_def_008_inventory_receive_accumulates_without_wiping_other_warehouses(inv_):
    """INT-DEF-008 (STK-001/002): Receiving stock stays strictly additive and isolated per warehouse."""
    stores = inv_["stores"]
    wh1 = inv_["wh"]
    wh2 = inv_["whs2"]
    part = inv_["part"]

    inventory_services.receive(
        wh2, part, "20", reference="SEED-OTHER-WH", actor=stores.user,
    )
    inventory_services.receive(
        wh1, part, "98", reference="E2E_INITIAL_LOT", actor=stores.user,
    )
    inventory_services.receive(
        wh1, part, "100", reference="PO-1002", actor=stores.user,
    )

    bal1 = StockBalance.objects.get(warehouse=wh1, part=part)
    bal2 = StockBalance.objects.get(warehouse=wh2, part=part)
    assert bal1.on_hand == Decimal("198.000")
    assert bal2.on_hand == Decimal("20.000")


def test_int_def_009_outbox_multi_endpoint_partial_failure_and_idempotent_retry(org_a):
    """INT-DEF-009 (ASY-WHK-003/004): Partial webhook failure delivers to healthy targets without duplicate retries."""
    ep_broken = WebhookEndpoint.objects.create(
        organization=org_a,
        name="A Broken Endpoint",
        target_url="https://broken.example.com/hook/",
        secret_token="sec_broken",
        event_pattern="work_order.*",
        is_active=True,
    )
    ep_healthy = WebhookEndpoint.objects.create(
        organization=org_a,
        name="B Healthy Endpoint",
        target_url="https://healthy.example.com/hook/",
        secret_token="sec_healthy",
        event_pattern="work_order.*",
        is_active=True,
    )

    event = publish_integration_event(
        org_a,
        event_type="work_order.completed",
        aggregate_type="work_order",
        aggregate_id="WO-INT-009",
        payload={"status": "COMPLETED"},
    )

    calls = []

    def fake_send(req, timeout=5):
        calls.append(req.full_url)
        if req.full_url == ep_broken.target_url:
            raise ConnectionError("broken downstream")
        resp = MagicMock()
        resp.status = 200
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = None
        return resp

    with patch("apps.core.outbox._send_webhook_request", side_effect=fake_send):
        process_pending_events(batch_size=10)
        event.refresh_from_db()
        assert event.status == IntegrationEvent.Status.PENDING
        assert event.retry_count == 1
        assert calls == [ep_broken.target_url, ep_healthy.target_url]
        assert str(ep_healthy.pk) in event.metadata.get("delivered_endpoint_ids", [])

        # Simulate remaining retry attempts until dead-lettered (max_retries == 5)
        for _ in range(4):
            process_pending_events(batch_size=10)
            event.refresh_from_db()

    assert event.status == IntegrationEvent.Status.FAILED
    assert event.retry_count == 5
    # Healthy endpoint was delivered exactly once; broken endpoint retried 5 times total
    assert calls.count(ep_healthy.target_url) == 1
    assert calls.count(ep_broken.target_url) == 5

    # Verify transient failure on first endpoint recovers without duplicating healthy endpoint
    event2 = publish_integration_event(
        org_a,
        event_type="work_order.completed",
        aggregate_type="work_order",
        aggregate_id="WO-INT-010",
        payload={"status": "COMPLETED"},
    )
    calls2 = []

    def recover_on_second_send(req, timeout=5):
        calls2.append(req.full_url)
        if req.full_url == ep_broken.target_url and calls2.count(ep_broken.target_url) == 1:
            raise ValueError("Transient SSRF/network hiccup")
        resp = MagicMock()
        resp.status = 200
        resp.__enter__.return_value = resp
        resp.__exit__.return_value = None
        return resp

    with patch("apps.core.outbox._send_webhook_request", side_effect=recover_on_second_send):
        process_pending_events(batch_size=10)
        event2.refresh_from_db()
        assert event2.status == IntegrationEvent.Status.PENDING
        assert event2.retry_count == 1

        process_pending_events(batch_size=10)
        event2.refresh_from_db()

    assert event2.status == IntegrationEvent.Status.PUBLISHED
    assert calls2.count(ep_healthy.target_url) == 1
    assert calls2.count(ep_broken.target_url) == 2


def test_local_multi_role_api_auth_and_isolation_matrix(org_a, org_b, site_a1, make_member, make_portal_client, api, as_user):
    """Verify unauthenticated 401, cross-tenant isolation, and role RBAC across prioritized endpoints."""
    # Unauthenticated requests return 401
    for path in (
        "/api/v1/work-orders/",
        "/api/v1/sites/",
        "/api/v1/parts/",
        "/api/v1/dashboards/operations/",
        "/api/v1/webhooks/",
    ):
        assert api.get(path).status_code == 401

    dispatcher = make_member(org_a, "matrix-disp@alpha.test", "service_dispatcher")
    tech = make_member(org_a, "matrix-tech@alpha.test", "technician")
    stores = make_member(org_a, "matrix-stores@alpha.test", "stores_manager")
    client_user, _, _ = make_portal_client(org_a, email="matrix-client@alpha.test")
    other_tech = make_member(org_b, "matrix-other@beta.test", "technician")

    # Role access boundaries
    assert as_user(dispatcher.user, org_a).get("/api/v1/work-orders/").status_code == 200
    assert as_user(stores.user, org_a).get("/api/v1/parts/").status_code == 200
    assert as_user(tech.user, org_a).get("/api/v1/workspace/jobs/").status_code == 200
    assert as_user(client_user, org_a).get("/api/v1/parts/").status_code == 403
    assert as_user(client_user, org_a).get("/api/v1/work-orders/").status_code == 403

    # Cross-tenant header rejection (Beta member cannot read Alpha org)
    assert as_user(other_tech.user, org_a).get("/api/v1/work-orders/").status_code == 403
