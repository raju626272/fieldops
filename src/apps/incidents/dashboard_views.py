from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import CharField, Count, Exists, OuterRef, Q, Sum
from django.db.models.functions import Cast
from django.shortcuts import render
from django.utils import timezone

from apps.rbac import cache as rbac_cache
from apps.rbac import services as rbac
from apps.ui.pagination import paginate_dashboard_queryset
from apps.workorders.models import WorkOrder

from .models import Downtime, ServiceRequest
from .workflow import CLOSED, REJECTED

ROLE_TITLES = {
    "owner": "Organization Owner",
    "admin": "Organization Owner",
    "service_dispatcher": "Service Dispatcher",
    "operations_manager": "Operations Manager",
    "asset_manager": "Asset Manager",
    "maintenance_planner": "Maintenance Planner",
    "supervisor": "Maintenance Supervisor",
    "technician": "Lead Field Technician",
    "field_technician": "Lead Field Technician",
    "stores_manager": "Stores / Inventory Manager",
    "stores_inventory": "Stores / Inventory Manager",
    "service_manager": "Service & SLA Manager",
    "auditor": "Compliance & Audit Officer",
    "compliance": "Compliance & Audit Officer",
    "client_requester": "Client / Requester",
}


def _dashboard_context(request, *, platform=False):
    if platform:
        # Rule D-008: Platform admin has no tenant rights and cannot access tenant operational data
        raise PermissionDenied("Platform administrators do not have access to tenant operational data.")

    from apps.assets.models import Asset
    from apps.audit.models import AuditLog
    from apps.incidents import selectors
    from apps.sla.models import SLABreach, SLATracking

    membership = request.membership
    organization = request.organization
    now = timezone.now()
    if membership is None or not membership.is_active:
        raise PermissionDenied
    rbac_bundle = rbac_cache.get_membership_rbac_bundle(membership)
    role_keys = set(rbac_bundle["role_keys"])
    if "admin" in role_keys or rbac.is_owner(membership):
        title = "Organization Owner"
    else:
        title = next((ROLE_TITLES[key] for key in (
            "operations_manager", "service_dispatcher", "asset_manager", "maintenance_planner", "supervisor", "technician",
            "stores_manager", "service_manager", "auditor", "client_requester") if key in role_keys),
            "Incident & Service Dashboard")

    has_incidents = (rbac.has_permission_anywhere(membership, "incident.view") or
                     rbac.has_permission_anywhere(membership, "incident.view_assigned"))
    has_work_orders = (rbac.has_permission_anywhere(membership, "work_order.view") or
                       rbac.has_permission_anywhere(membership, "work_order.view_assigned"))
    has_sla = rbac.has_permission_anywhere(membership, "sla.view")
    has_audit = rbac.has_permission_anywhere(membership, "audit.view")
    requester_only = ("client_requester" in role_keys and not has_incidents)
    if "client_requester" in role_keys:
        from apps.portal.selectors import granted_assets_for

        has_owned = Asset.objects.for_organization(organization).filter(owner=membership).exclude(
            status__in=("RETIRED", "DISPOSED")
        ).exists()
        client_no_assets = not (has_owned or granted_assets_for(membership).exists())
    else:
        client_no_assets = False

    if has_incidents:
        requests = selectors.requests_for(membership, organization, "incident.view_assigned")
    elif requester_only:
        requests = ServiceRequest.objects.for_organization(organization).filter(reported_by=membership)
    else:
        requests = ServiceRequest.objects.for_organization(organization).none()

    if rbac.has_permission_anywhere(membership, "work_order.view"):
        work_orders = rbac.site_scope(membership, "work_order.view").filter(
            WorkOrder.objects.for_organization(organization), "site_id")
    elif rbac.has_permission_anywhere(membership, "work_order.view_assigned"):
        work_orders = WorkOrder.objects.for_organization(organization).filter(assigned_to=membership)
    elif has_incidents:
        work_orders = WorkOrder.objects.for_organization(organization).filter(
            source_request__in=requests.order_by().select_related(None).values("pk"))
    else:
        work_orders = WorkOrder.objects.for_organization(organization).none()

    if has_audit:
        if has_incidents and rbac.site_scope(membership, "incident.view").all_sites:
            audits = AuditLog.objects.for_organization(organization).filter(
                Q(action__startswith="incident.") | Q(target_type="incidents.servicerequest")
            ).order_by("-occurred_at")
        else:
            request_target_ids = requests.order_by().select_related(None).annotate(
                pk_str=Cast("pk", output_field=CharField())
            ).values("pk_str")
            audits = AuditLog.objects.for_organization(organization).filter(
                Q(action__startswith="incident.")
                | Q(target_type="incidents.servicerequest", target_id__in=request_target_ids)
            ).order_by("-occurred_at")
    else:
        audits = AuditLog.objects.none()
    if has_sla:
        breaches = SLABreach.objects.for_organization(organization).filter(
            tracking__request_id__in=requests.order_by().select_related(None).values("pk"))
    else:
        breaches = SLABreach.objects.none()

    if not any((has_incidents, has_work_orders, has_sla, has_audit,
                "client_requester" in role_keys)):
        raise PermissionDenied

    active_requests = requests.exclude(status__in=(CLOSED, REJECTED, "CANCELLED"))
    active_downtime = Downtime.objects.filter(
        request__in=active_requests.order_by().select_related(None).values("pk"), ended_at__isnull=True
    )
    open_work_orders = work_orders.exclude(status__in=(WorkOrder.Status.CLOSED, WorkOrder.Status.CANCELLED))
    sla_risk = SLATracking.objects.filter(
        request__in=active_requests.order_by().select_related(None).values("pk"),
        status=SLATracking.Status.ACTIVE,
    ).filter(
        Q(response_state="PENDING", response_due_at__lte=now + timedelta(hours=1)) |
        Q(resolution_state="PENDING", resolution_due_at__lte=now + timedelta(hours=1)))
    show_breakdown_panels = bool(platform or (role_keys & {"asset_manager", "owner", "service_manager", "service_dispatcher"}))
    show_impact_panel = bool(platform or (role_keys & {"owner", "service_manager", "service_dispatcher"}))

    from django.conf import settings
    from django.core.cache import cache

    use_summary_cache = bool(
        not platform
        and getattr(settings, "READ_CACHE_ENABLED", False)
        and not getattr(settings, "TESTING", False)
    )
    summary_cache_key = None
    cached_summary = None
    if use_summary_cache:
        org_ver, mem_ver = rbac_cache.get_membership_nav_versions(membership)
        summary_cache_key = (
            f"inc_dash_summary:{organization.pk}:{membership.pk}:v{org_ver}:{mem_ver}"
        )
        cached_summary = cache.get(summary_cache_key)

    can = {
        "create": (not platform and (rbac.has_permission_anywhere(membership, "incident.create") or
                                     selectors.is_owned_asset_reporter(membership))),
        "triage": not platform and rbac.has_permission_anywhere(membership, "incident.triage"),
        "approve": not platform and rbac.has_permission_anywhere(membership, "incident.approve"),
        "convert": not platform and rbac.has_permission_anywhere(membership, "work_order.create"),
        "assign": not platform and rbac.has_permission_anywhere(membership, "work_order.assign"),
        "dispatch": not platform and rbac.has_permission_anywhere(membership, "work_order.dispatch"),
        "confirm": not platform and rbac.has_permission_anywhere(membership, "incident.confirm"),
        "close": not platform and rbac.has_permission_anywhere(membership, "incident.close"),
        "sla_ack": not platform and rbac.has_permission_anywhere(membership, "sla.acknowledge"),
        "sla_process": not platform and rbac.has_permission_anywhere(membership, "sla.process"),
        "plan": not platform and rbac.has_permission_anywhere(membership, "work_order.plan"),
        "sla": platform or has_sla,
        "audit": platform or has_audit,
        "asset_view": not platform and membership is not None and rbac.has_permission_anywhere(membership, "asset.view"),
        "open_incidents": not platform and has_incidents,
        "open_work_orders": not platform and has_work_orders,
        "parts": not platform and membership is not None and rbac.has_permission_anywhere(membership, "inventory.view"),
        "asset_manage": not platform and membership is not None and rbac.has_permission_anywhere(membership, "asset.update"),
        "sla_manage": not platform and membership is not None and rbac.has_permission_anywhere(membership, "sla.manage"),
    }
    parts = []
    stock_by_part = {}
    if can["parts"]:
        from apps.inventory.models import StockBalance, WorkOrderPart

        parts = list(WorkOrderPart.objects.for_organization(organization).filter(
            work_order__in=work_orders, status__in=("REQUESTED", "RESERVED")).select_related(
                "work_order", "part", "warehouse").order_by("created_at")[:12])
        part_ids = {p.part_id for p in parts}
        if part_ids:
            stock = StockBalance.objects.for_organization(organization).filter(part_id__in=part_ids)
            stock_scope = rbac.site_scope(membership, "inventory.view")
            stock = stock_scope.filter(stock, "warehouse__site_id")
            stock_by_part = {row["part_id"]: row for row in stock.values("part_id").annotate(
                on_hand=Sum("on_hand"), reserved=Sum("reserved"))}
            for line in parts:
                balance = stock_by_part.get(line.part_id, {})
                line.available_stock = (balance.get("on_hand") or 0) - (balance.get("reserved") or 0)
                line.shortage = max(line.remaining_to_issue - line.available_stock, 0)

    if cached_summary is not None:
        repeated_assets = cached_summary["repeated_assets"]
        by_category = cached_summary["by_category"]
        by_site = cached_summary["by_site"]
        by_impact = cached_summary["by_impact"]
        req_agg = cached_summary["req_agg"]
        wo_agg = cached_summary["wo_agg"]
        downtime_count = cached_summary["downtime_count"]
    else:
        repeated_assets = (
            list(active_requests.values("asset_id", "asset__asset_tag", "asset__name", "site__code").annotate(
                report_count=Count("pk")).filter(report_count__gte=2).order_by("-report_count", "asset__asset_tag")[:8])
            if show_breakdown_panels else []
        )
        by_category = (
            list(active_requests.values("asset__category__name").annotate(
                total=Count("pk")).order_by("-total")[:8])
            if show_breakdown_panels else []
        )
        by_site = (
            list(active_requests.values("site__code").annotate(total=Count("pk")).order_by("-total")[:8])
            if show_breakdown_panels else []
        )
        by_impact = (
            list(active_requests.values("service_impact").annotate(total=Count("pk")).order_by("-total"))
            if show_impact_panel else []
        )
        live_wo_subq = WorkOrder.objects.filter(source_request=OuterRef("pk")).exclude(
            status__in=(WorkOrder.Status.CANCELLED, WorkOrder.Status.CLOSED)
        )
        assigned_wo_subq = WorkOrder.objects.filter(source_request=OuterRef("pk"), assigned_to__isnull=False)
        req_agg = active_requests.order_by().aggregate(
            open=Count("pk", distinct=True),
            critical=Count("pk", filter=Q(severity="CRITICAL"), distinct=True),
            high=Count("pk", filter=Q(severity__in=("HIGH", "CRITICAL")), distinct=True),
            unassigned=Count("pk", filter=Q(assigned_team="") & ~Exists(assigned_wo_subq), distinct=True),
            planning=Count("pk", filter=Q(status="APPROVED") & ~Exists(live_wo_subq), distinct=True),
        )
        wo_agg = open_work_orders.order_by().aggregate(
            work_orders=Count("pk", distinct=True),
            overdue_work_orders=Count("pk", filter=Q(due_at__lt=now), distinct=True),
        )
        downtime_count = active_downtime.count()
        if summary_cache_key:
            cache.set(
                summary_cache_key,
                {
                    "repeated_assets": repeated_assets,
                    "by_category": by_category,
                    "by_site": by_site,
                    "by_impact": by_impact,
                    "req_agg": req_agg,
                    "wo_agg": wo_agg,
                    "downtime_count": downtime_count,
                },
                timeout=20,
            )
    is_client_req_only = not platform and "client_requester" in role_keys and not has_incidents
    req_qs = (
        (requests if is_client_req_only else active_requests)
        .select_related("asset", "asset__zone", "site", "reported_by__user")
        .order_by("-created_at")
    )
    req_total = None if is_client_req_only else (req_agg["open"] or 0)
    requests_page_obj, requests_params = paginate_dashboard_queryset(
        request, req_qs, page_param="req_page", per_page=12, total_count=req_total
    )
    request_rows = list(requests_page_obj)

    wo_qs = open_work_orders.select_related(
        "site", "asset", "source_request", "assigned_to__user"
    ).order_by("due_at", "-created_at")
    work_orders_page_obj, wo_params = paginate_dashboard_queryset(
        request, wo_qs, page_param="wo_page", per_page=12, total_count=(wo_agg["work_orders"] or 0)
    )
    work_order_rows = list(work_orders_page_obj)
    recent_audits = list(audits.order_by("-occurred_at")[:10]) if can["audit"] else []
    if can["sla"]:
        open_breaches_probe = list(
            breaches.filter(status=SLABreach.Status.OPEN).select_related("tracking__request", "site").order_by("-breached_at")[:11]
        )
        if len(open_breaches_probe) <= 10:
            sla_breaches_count = len(open_breaches_probe)
        else:
            sla_breaches_count = breaches.filter(status=SLABreach.Status.OPEN).count()
        open_breaches = open_breaches_probe[:10]

        at_risk_probe = list(sla_risk.select_related("request", "site").order_by("response_due_at", "resolution_due_at")[:11])
        if len(at_risk_probe) <= 10:
            sla_risk_count = len(at_risk_probe)
        else:
            sla_risk_count = sla_risk.count()
        at_risk = at_risk_probe[:10]
    else:
        open_breaches = []
        sla_breaches_count = 0
        at_risk = []
        sla_risk_count = 0

    unassigned_count = req_agg["unassigned"] or 0
    return {
        "platform": platform, "dashboard_title": title, "role_keys": role_keys,
        "requests": request_rows, "work_orders": work_order_rows, "parts": parts,
        "requests_page_obj": requests_page_obj, "requests_params": requests_params,
        "work_orders_page_obj": work_orders_page_obj, "wo_params": wo_params,
        "recent_audits": recent_audits, "open_breaches": open_breaches,
        "at_risk": at_risk,
        "repeated_assets": repeated_assets, "by_category": by_category, "by_site": by_site,
        "by_impact": by_impact,
        "counts": {
            "open": req_agg["open"] or 0,
            "critical": req_agg["critical"] or 0,
            "high": req_agg["high"] or 0,
            "unassigned": unassigned_count,
            "downtime": downtime_count, "planning": req_agg["planning"] or 0,
            "work_orders": wo_agg["work_orders"] or 0, "sla_risk": sla_risk_count,
            "sla_breaches": sla_breaches_count,
            "overdue_work_orders": wo_agg["overdue_work_orders"] or 0,
            "organizations": requests.values("organization_id").distinct().count() if platform else 1,
        },
        "can": can, "has_incidents": has_incidents, "has_work_orders": has_work_orders,
        "has_sla": has_sla, "has_audit": has_audit,
        "is_portal_client": not platform and bool(rbac_bundle.get("portal_enabled")),
        "client_portal_gap": client_no_assets,
        "as_of": now,
    }


@login_required
def dashboard(request):
    if getattr(request, "tenant_error", None) or getattr(request, "membership", None) is None:
        raise PermissionDenied
    return render(request, "incidents/dashboard.html", _dashboard_context(request))


@login_required
def platform_dashboard(request):
    # Rule D-008: Platform Super Admin is restricted to platform governance.
    # Tenant operational data (incidents, work orders, assets) cannot be accessed by platform admin.
    raise PermissionDenied("Platform administrators do not have access to tenant operational data.")
