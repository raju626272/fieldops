"""
Setup script for Job Completion Screen QA Playwright tests.

Ensures a work order exists in IN_PROGRESS state with:
- Technician assigned (lead.technician@apexindustrial.com)
- Labor entry logged
- Evidence file attached (for corrective type)
- Checklist bypassed
- No existing sign-off (cleaned before each run)

Outputs the work order PK for test consumption.
"""
import json
from decimal import Decimal

from _qa_common import bootstrap_django, get_or_create_qa_work_order

bootstrap_django()


def reset_completion_work_order():
    """Reset a work order to IN_PROGRESS with labor and evidence for completion tests."""
    from axes.models import AccessAttempt
    from django.core.files.uploadedfile import SimpleUploadedFile
    from django.utils import timezone

    from apps.tenancy.models import Membership
    from apps.workorders.models import WorkOrder, WorkOrderLabor, WorkOrderSignoff

    AccessAttempt.objects.all().delete()

    tech_member = Membership.objects.get(user__email="lead.technician@apexindustrial.com")
    org = tech_member.organization
    owner = Membership.objects.filter(organization=org, user__email="admin@apexindustrial.com").first() or tech_member

    wo = get_or_create_qa_work_order(
        org,
        tech_member,
        owner,
        title="QA Chiller Inspection & Customer Signoff Verification",
        description="Automated QA completion verification work order.",
        require_site_error=True,
    )

    # Force to IN_PROGRESS and bypass checklist gating
    WorkOrder.objects.filter(pk=wo.pk).update(
        status=WorkOrder.Status.IN_PROGRESS,
        checklist_required=False,
    )
    wo.refresh_from_db()

    # Ensure at least one labor entry exists
    if not WorkOrderLabor.objects.filter(work_order=wo).exists():
        WorkOrderLabor.objects.create(
            organization=org,
            work_order=wo,
            technician=tech_member,
            entered_by=tech_member.user,
            work_date=timezone.localdate(),
            hours=Decimal("1.50"),
            description="QA setup: diagnostic and inspection labor",
        )

    # Upload a text evidence file via service if corrective and no evidence exists
    from apps.workspace import selectors as ws_selectors
    from apps.workspace import services as ws_services

    try:
        ctx = ws_selectors.get_job_completion_context(tech_member, str(wo.pk))
        has_evidence = ctx.get("has_evidence", False)
    except Exception:
        has_evidence = False

    if wo.work_type == "CORRECTIVE" and not has_evidence:
        dummy = SimpleUploadedFile(
            "qa_evidence.txt",
            b"QA test evidence document for completion screen verification.",
            content_type="text/plain",
        )
        ws_services.upload_job_evidence(
            wo,
            file=dummy,
            description="QA evidence doc",
            membership=tech_member,
            actor=tech_member.user,
        )

    # Clean any existing sign-off so the form is available
    WorkOrderSignoff.objects.filter(work_order=wo).delete()

    result = {
        "work_order_pk": str(wo.pk),
        "order_number": wo.order_number,
        "tech_email": "lead.technician@apexindustrial.com",
        "tech_password": "Password123!",
        "status": wo.status,
        "work_type": wo.work_type,
    }
    print(json.dumps(result))
    return result


if __name__ == "__main__":
    reset_completion_work_order()
