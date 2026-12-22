"""Reset QA parts consumption work order, warehouse, part, stock, and issued line."""
import json
from decimal import Decimal

from _qa_common import bootstrap_django, get_or_create_qa_work_order

bootstrap_django()


def reset_test_parts():
    from apps.inventory import services as inv_services
    from apps.inventory.models import Part, StockBalance, Warehouse, WorkOrderPart
    from apps.tenancy.models import Membership
    from apps.workorders.models import WorkOrder, WorkOrderMaterial
    tech = Membership.objects.get(user__email="lead.technician@apexindustrial.com")
    org = tech.organization
    owner = Membership.objects.filter(organization=org, user__email="admin@apexindustrial.com").first() or tech

    wo = get_or_create_qa_work_order(
        org,
        tech,
        owner,
        title="QA Parts Consumption Verification",
        description="Automated QA parts consumption verification work order.",
    )
    if wo.status != WorkOrder.Status.IN_PROGRESS:
        WorkOrder.objects.filter(pk=wo.pk).update(status=WorkOrder.Status.IN_PROGRESS)
        wo.refresh_from_db()

    wh = Warehouse.objects.filter(organization=org, site=wo.site, is_active=True).order_by("created_at").first()
    if wh is None:
        wh = Warehouse.objects.create(
            organization=org,
            site=wo.site,
            code="WH-CMB-MAIN",
            name="Colombo Site Warehouse",
            is_active=True,
        )
    part, _ = Part.objects.get_or_create(
        organization=org,
        part_number="PUMP-SEAL-20",
        defaults={"name": "Mechanical Pump Seal Kit", "unit": "EA", "min_stock": Decimal("2"), "max_stock": Decimal("50")},
    )

    # Ensure warehouse stock
    sb = StockBalance.objects.filter(warehouse=wh, part=part).first()
    if not sb or sb.on_hand < 10:
        inv_services.receive(wh, part, "20.000", actor=owner.user, reference="QA-RESET", reason="Stock for QA test")

    line = WorkOrderPart.objects.filter(work_order=wo, part=part).first()
    if not line:
        line = inv_services.request_part(wo, part, "5.000", actor=owner.user, membership=owner)

    # Clean existing material records
    WorkOrderMaterial.objects.filter(work_order=wo, part_line=line).delete()

    line.quantity_requested = Decimal("5.000")
    line.quantity_issued = Decimal("0.000")
    line.quantity_consumed = Decimal("0.000")
    line.quantity_returned = Decimal("0.000")
    line.status = WorkOrderPart.Status.REQUESTED
    line.save()

    # Reserve and issue 5 units
    inv_services.reserve(line, wh, Decimal("5.000"), actor=owner.user)
    inv_services.issue(line, wh, Decimal("5.000"), actor=owner.user)
    line.refresh_from_db()
    print(json.dumps({
        "work_order_pk": str(wo.pk),
        "order_number": wo.order_number,
        "part_number": part.part_number,
        "part_line_pk": str(line.pk),
    }))


if __name__ == "__main__":
    reset_test_parts()
