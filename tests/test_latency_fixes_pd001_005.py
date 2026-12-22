"""Regression tests for the PD-001..PD-005 latency fixes."""
import importlib.util
from pathlib import Path

import pytest
from django import forms
from django.conf import settings
from django.forms.renderers import DjangoTemplates
from django.utils.safestring import mark_safe

from apps.tenancy.models import Membership
from apps.ui.renderers import FastSelectRenderer
from tests.conftest import User

BACKEND = "django.contrib.auth.backends.ModelBackend"

REPO = Path(__file__).resolve().parents[1]


class _SelectForm(forms.Form):
    plain = forms.ChoiceField(
        choices=[("", "---------"), ("a<b", 'Pump "A" & <Valve>'), (7, 1234567), (mark_safe("x&amp;y"), mark_safe("<b>ok</b>"))],
        widget=forms.Select(attrs={"class": "form-select", "data-x": 'q"uote', "autofocus": True, "data-off": False}),
    )
    grouped = forms.ChoiceField(choices=[("Site <1>", [("1", "One"), ("2", "Two")]), ("3", "Three")], disabled=True)
    many = forms.MultipleChoiceField(choices=[("p", "P"), ("q", "Q")])
    empty = forms.ChoiceField(choices=[])


@pytest.mark.parametrize("data", [None, {"plain": "a<b", "grouped": "2", "many": ["p", "q"]}])
def test_fast_select_markup_is_identical_to_django(data):
    for name in _SelectForm.base_fields:
        stock = str(_SelectForm(data, renderer=DjangoTemplates())[name])
        fast = str(_SelectForm(data, renderer=FastSelectRenderer())[name])
        assert fast == stock


def test_fast_renderer_is_the_project_default():
    assert settings.FORM_RENDERER == "apps.ui.renderers.FastSelectRenderer"


@pytest.fixture
def owner_client(client, make_org, make_member):
    org = make_org("Lazy Roles Co", "owner@lazy.test")
    member = make_member(org, "planner@lazy.test", "maintenance_planner")
    client.force_login(User.objects.get(email="owner@lazy.test"), backend=BACKEND)
    return client, org, member


@pytest.mark.django_db
def test_roles_page_does_not_embed_every_members_permission_matrix(owner_client):
    client, org, member = owner_client
    page = client.get("/app/roles/")
    assert page.status_code == 200
    assert b'id="perm-grid-' not in page.content and b'name="membership_id"' not in page.content
    assert f"/app/roles/?edit={member.pk}".encode() in page.content


@pytest.mark.django_db
def test_permission_editor_is_served_for_one_member(owner_client):
    client, org, member = owner_client
    html = client.get(f"/app/roles/?edit={member.pk}").content.decode()
    assert f'name="membership_id" value="{member.pk}"' in html
    assert html.count("<form") == 1
    assert 'name="permissions"' in html and "checked" in html
    assert "csrfmiddlewaretoken" in html
    assert "<html" not in html


@pytest.mark.django_db
def test_permission_editor_is_owner_only_and_tenant_scoped(owner_client, client, make_org, make_member):
    owner, org, member = owner_client
    other = make_org("Other Tenant Co", "owner@other.test")
    foreign = Membership.objects.unscoped().get(organization=other, user__email="owner@other.test")
    assert owner.get(f"/app/roles/?edit={foreign.pk}").status_code == 404
    assert owner.get("/app/roles/?edit=not-a-uuid").status_code == 404

    make_member(org, "admin@lazy.test", "admin")
    client.logout()
    client.force_login(User.objects.get(email="admin@lazy.test"), backend=BACKEND)
    assert client.get(f"/app/roles/?edit={member.pk}").status_code == 403


@pytest.mark.django_db
def test_known_count_paginator_counts_once(make_org):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.ui.pagination import KnownCountPaginator

    org = make_org("Count Once Co", "owner@count.test")
    paginator = KnownCountPaginator(Membership.objects.unscoped().filter(organization=org).order_by("pk"), 5)
    with CaptureQueriesContext(connection) as queries:
        assert paginator.count == 1
        assert paginator.num_pages == 1
        paginator.page(1)
        assert paginator.count == 1
    assert sum("COUNT(" in q["sql"] for q in queries.captured_queries) == 1
    assert KnownCountPaginator([], 5, total_count=42).count == 42


@pytest.mark.django_db
def test_prefetched_rbac_bundles_match_and_follow_invalidation(make_org, make_member):
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    from apps.rbac import cache as rbac_cache
    from apps.rbac import services as rbac
    from apps.rbac.models import Role

    org = make_org("Prefetch Co", "owner@prefetch.test")
    techs = [make_member(org, f"tech{i}@prefetch.test", "technician") for i in range(3)]
    planner = make_member(org, "planner@prefetch.test", "maintenance_planner")
    expected = {m.pk: rbac.has_permission_anywhere(m, "work_order.start") for m in techs + [planner]}

    fresh = list(Membership.objects.unscoped().filter(pk__in=expected))
    for m in fresh:
        m._rbac_bundle_cache = None
    rbac_cache.prefetch_membership_rbac_bundles(fresh)
    with CaptureQueriesContext(connection) as queries:
        got = {m.pk: rbac.has_permission_anywhere(m, "work_order.start") for m in fresh}
    assert got == expected and expected[techs[0].pk] is True
    assert len(queries) == 0  # served from the prefetched bundles

    # Changing roles bumps the version counters, so neither Redis nor the local memo is reused.
    owner = Membership.objects.unscoped().get(organization=org, user__email="owner@prefetch.test")
    auditor = Role.objects.unscoped().get(organization=org, system_key="auditor")
    rbac.set_membership_roles(techs[0], [auditor], actor=owner.user, system=True)
    changed = Membership.objects.unscoped().get(pk=techs[0].pk)
    rbac_cache.prefetch_membership_rbac_bundles([changed])
    assert rbac.has_permission_anywhere(changed, "work_order.start") is False


def test_render_start_enables_db_pool_for_the_web_process_only():
    spec = importlib.util.spec_from_file_location("render_start", REPO / "scripts" / "render_start.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.child_env("web", {})["DB_POOL"] == "true"
    assert module.child_env("celery", {"DB_POOL": "true"})["DB_POOL"] == "false"
    assert module.child_env("web", {"DB_POOL": "false"})["DB_POOL"] == "false"

