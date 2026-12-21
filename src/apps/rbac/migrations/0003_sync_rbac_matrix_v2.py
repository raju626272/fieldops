"""Idempotent data migration reconciling all existing organizations' system roles
with the canonical RBAC v2 permission matrix and invalidating RBAC caches.

Safe for pre-deploy execution using the migrator connection; never modifies custom
tenant roles (``system_key == ''``).
"""
from __future__ import annotations

from fnmatch import fnmatchcase

from django.db import migrations


def _sync_system_roles_forward(apps, schema_editor):
    from apps.rbac import cache as rbac_cache
    from apps.rbac import catalog
    from apps.rbac.role_templates import TEMPLATES

    Permission = apps.get_model("rbac", "Permission")
    Role = apps.get_model("rbac", "Role")
    RolePermission = apps.get_model("rbac", "RolePermission")
    Organization = apps.get_model("tenancy", "Organization")

    # 1. Mirror in-code permission catalog into rbac_permission
    existing_perms = {p.code: p for p in Permission.objects.all()}
    to_create = []
    to_update = []
    for d in catalog.all_defs():
        perm = existing_perms.get(d.code)
        if perm is None:
            perm = Permission(code=d.code, module=d.module, description=d.description)
            to_create.append(perm)
            existing_perms[d.code] = perm
        elif (perm.module, perm.description) != (d.module, d.description):
            perm.module = d.module
            perm.description = d.description
            to_update.append(perm)
    if to_create:
        Permission.objects.bulk_create(to_create, ignore_conflicts=True)
        existing_perms = {p.code: p for p in Permission.objects.all()}
    if to_update:
        Permission.objects.bulk_update(to_update, ["module", "description"])

    all_codes = catalog.all_codes()
    expected_by_key = {}
    for tpl in TEMPLATES:
        matched = {c for c in all_codes if any(fnmatchcase(c, p) for p in tpl.patterns)}
        literal = {p for p in tpl.patterns if not any(ch in p for ch in "*?[")}
        expected_by_key[tpl.key] = {
            c for c in matched
            if c in literal or not any(fnmatchcase(c, x) for x in tpl.excludes)
        }

    tpl_by_key = {t.key: t for t in TEMPLATES}

    # 2. Reconcile system roles per organization without touching custom roles
    for org in Organization.objects.all().iterator():
        system_roles = list(Role.objects.filter(organization=org).exclude(system_key=""))
        by_key = {r.system_key: r for r in system_roles}

        for tpl in TEMPLATES:
            role = by_key.get(tpl.key)
            if role is None:
                role = Role.objects.create(
                    organization=org,
                    name=tpl.name,
                    description=tpl.description,
                    system_key=tpl.key,
                    is_owner=tpl.is_owner,
                )
                by_key[tpl.key] = role
            elif role.name != tpl.name or role.description != tpl.description:
                role.name = tpl.name
                role.description = tpl.description
                role.save(update_fields=["name", "description"])

        rp_create = []
        for sys_key, role in by_key.items():
            tpl = tpl_by_key.get(sys_key)
            if tpl is None:
                continue
            expected = expected_by_key[sys_key]
            have = set(
                RolePermission.objects.filter(role=role).values_list("permission__code", flat=True)
            )
            for code in sorted(expected - have):
                if code in existing_perms:
                    rp_create.append(RolePermission(role=role, permission=existing_perms[code]))
            if not tpl.is_owner:
                extra = have - expected
                if extra:
                    RolePermission.objects.filter(role=role, permission__code__in=extra).delete()

        if rp_create:
            RolePermission.objects.bulk_create(rp_create, ignore_conflicts=True)

        rbac_cache.invalidate_org_rbac(org.pk)


class Migration(migrations.Migration):

    dependencies = [
        ("rbac", "0002_membership_role_site_scope"),
        ("tenancy", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(_sync_system_roles_forward, migrations.RunPython.noop),
    ]
