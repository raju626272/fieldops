"""Shared bootstrap and work-order setup helpers for local QA reset scripts."""
import os
import sys
from pathlib import Path


def bootstrap_django() -> None:
    """Load local .env variables and initialize Django with dev settings."""
    root = Path(__file__).resolve().parent.parent
    env_path = root / ".env"
    if env_path.exists():
        for line in env_path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            os.environ.setdefault(key.strip(), val.strip())

    src_dir = str(root / "src")
    if src_dir not in sys.path:
        sys.path.insert(0, src_dir)
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

    import django

    django.setup()


def get_or_create_qa_work_order(
    org,
    tech_member,
    owner_member,
    *,
    title: str,
    description: str,
    require_site_error: bool = False,
):
    """Fetch the earliest QA work order assigned to tech_member, or create one."""
    from apps.assets.models import Asset
    from apps.sites.models import Site
    from apps.workorders import services as wo_services
    from apps.workorders.models import WorkOrder

    wo = (
        WorkOrder.objects.filter(organization=org, assigned_to=tech_member)
        .order_by("created_at")
        .first()
    )
    if wo is not None:
        return wo

    site = Site.objects.filter(organization=org).first()
    asset = Asset.objects.filter(organization=org).first()
    if require_site_error and site is None:
        raise RuntimeError("No site found in Apex Industrial org. Run seed_demo_data.py first.")
    return wo_services.create_work_order(
        org,
        site=site,
        asset=asset,
        title=title,
        description=description,
        work_type=WorkOrder.WorkType.CORRECTIVE,
        priority=WorkOrder.Priority.HIGH,
        actor=owner_member.user,
        assigned_to=tech_member,
    )
