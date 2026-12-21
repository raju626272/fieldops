"""Regression tests for FieldOps_Nexus_90D_Backend_API_testing_Report fixes (DEF-001..003)."""
import pytest
from rest_framework.test import APIClient

from apps.tenancy.models import Organization


@pytest.mark.django_db
def test_def001_platform_org_status_rejects_invalid_and_empty_payloads(as_user, platform_admin, owner_a, org_a):
    # Auth / RBAC boundaries
    assert APIClient().post(f"/api/v1/platform/organizations/{org_a.pk}/status/", {"status": "SUSPENDED"}, format="json").status_code == 401
    assert as_user(owner_a, org_a).post(f"/api/v1/platform/organizations/{org_a.pk}/status/", {"status": "SUSPENDED"}, format="json").status_code == 403

    client = as_user(platform_admin)
    url = f"/api/v1/platform/organizations/{org_a.pk}/status/"

    for bad_payload in (
        {"status": "NOT_A_STATUS"},
        {"status": "PENDING"},
        {},
        {"unknown_key": "value"},
        {"reason": "missing status or active flag"},
        {"active": "not-a-bool"},
    ):
        for method in ("post", "patch"):
            resp = getattr(client, method)(url, bad_payload, format="json")
            assert resp.status_code == 400, f"{method.upper()} {bad_payload} returned {resp.status_code}: {resp.content}"
            org_a.refresh_from_db()
            assert org_a.status == Organization.Status.ACTIVE

    # Valid string status & boolean variants still succeed
    r_susp = client.patch(url, {"status": "SUSPENDED", "reason": "Audit check"}, format="json")
    assert r_susp.status_code == 200
    assert r_susp.json()["status"] == "SUSPENDED"

    r_act = client.post(url, {"status": "ACTIVE"}, format="json")
    assert r_act.status_code == 200
    assert r_act.json()["status"] == "ACTIVE"

    r_bool = client.post(url, {"is_active": False}, format="json")
    assert r_bool.status_code == 200
    assert r_bool.json()["status"] == "SUSPENDED"


@pytest.mark.django_db
def test_def002_users_and_members_filter_by_q_query_param(as_user, owner_a, org_a, make_member, tech_a):
    m_alice = make_member(org_a, "alice.unique@alpha.test", "technician")
    m_alice.user.full_name = "Alice Wrench"
    m_alice.user.save(update_fields=["full_name"])

    m_bob = make_member(org_a, "bob.planner@alpha.test", "maintenance_planner")
    m_bob.user.full_name = "Bob Planner"
    m_bob.user.save(update_fields=["full_name"])

    # Auth / RBAC boundaries
    assert APIClient().get("/api/v1/users/?q=Alice").status_code == 401
    assert as_user(tech_a, org_a).get("/api/v1/users/?q=Alice").status_code == 403

    client = as_user(owner_a, org_a)
    for base_path in ("/api/v1/users/", "/api/v1/members/"):
        r_name = client.get(f"{base_path}?q=Alice")
        assert r_name.status_code == 200
        body_name = r_name.json()
        assert body_name["count"] == 1
        assert body_name["results"][0]["email"] == "alice.unique@alpha.test"

        r_email = client.get(f"{base_path}?q=bob.planner@alpha.test")
        assert r_email.status_code == 200
        assert r_email.json()["count"] == 1
        assert r_email.json()["results"][0]["full_name"] == "Bob Planner"

        r_miss = client.get(f"{base_path}?q=__NO_MATCH_999__")
        assert r_miss.status_code == 200
        assert r_miss.json()["count"] == 0
        assert r_miss.json()["results"] == []

        r_search = client.get(f"{base_path}?search=Planner")
        assert r_search.status_code == 200
        assert r_search.json()["count"] == 1


@pytest.mark.django_db
def test_def003_dashboard_section_rejects_inverted_date_range(as_user, owner_a, org_a, site_a1):
    assert site_a1.organization_id == org_a.pk
    client = as_user(owner_a, org_a)

    for section in ("operations", "assets", "maintenance", "service", "inventory", "my-work"):
        r_bad = client.get(f"/api/v1/dashboards/{section}/?from=2026-12-20&to=2026-12-01")
        assert r_bad.status_code == 400, f"{section} returned {r_bad.status_code}: {r_bad.content}"
        assert r_bad.json()["error"]["code"] == "invalid_date"

    r_future_from = client.get("/api/v1/dashboards/operations/?from=2099-01-01")
    assert r_future_from.status_code == 400
    assert r_future_from.json()["error"]["code"] == "invalid_date"

    r_ok = client.get("/api/v1/dashboards/operations/?from=2026-12-01&to=2026-12-20")
    assert r_ok.status_code == 200
    assert r_ok.json()["date_window"]["from"] == "2026-12-01"
    assert r_ok.json()["date_window"]["to"] == "2026-12-20"

    r_same = client.get("/api/v1/dashboards/operations/?from=2026-12-10&to=2026-12-10")
    assert r_same.status_code == 200
    assert r_same.json()["date_window"]["days"] == 1
