"""Verification tests ensuring all dashboard and module KPI cards are clickable and RBAC-safe."""
from __future__ import annotations

import re
from html.parser import HTMLParser

import pytest
from django.urls import reverse

from apps.portal.models import PortalAccount

pytestmark = pytest.mark.django_db

_DRILLDOWN_RE = re.compile(r'data-drilldown-url="([^"]+)"')


class _KpiLinkParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        attr_map = dict(attrs)
        cls = attr_map.get("class", "")
        if "fx-kpi-link" in cls or "wo-status-card" in cls:
            href = attr_map.get("href")
            if href:
                self.links.append(href)


def _extract_kpi_links(html: str) -> list[str]:
    parser = _KpiLinkParser()
    parser.feed(html)
    return parser.links


def _extract_drilldowns(html: str) -> list[str]:
    return [u.replace("&amp;", "&") for u in _DRILLDOWN_RE.findall(html)]


def _assert_all_links_ok(client, urls: list[str]):
    for url in urls:
        if url.startswith("#"):
            continue
        resp = client.get(url)
        assert resp.status_code == 200, f"KPI target {url} returned HTTP {resp.status_code}"


@pytest.mark.parametrize(
    "role_key",
    [
        "admin",
        "asset_manager",
        "maintenance_planner",
        "service_dispatcher",
        "technician",
        "supervisor",
        "stores_manager",
        "service_manager",
        "auditor",
    ],
)
def test_home_dashboard_kpi_cards_clickable_and_rbac_safe(client, org_a, site_a1, make_member, role_key):
    member = make_member(org_a, f"{role_key}.kpi@alpha.test", role_key)
    client.force_login(member.user)
    resp = client.get(reverse("ui:home"))
    assert resp.status_code == 200
    html = resp.content.decode()
    links = _extract_kpi_links(html)
    kpi_cards = resp.context["kpi_cards"]
    assert len(kpi_cards) >= 3
    assert len(links) == len(kpi_cards), f"Expected all {len(kpi_cards)} KPI cards clickable for {role_key}, got {len(links)}"
    _assert_all_links_ok(client, links)


@pytest.mark.parametrize("section", ["operations", "assets", "maintenance", "service", "inventory"])
def test_analytics_hub_kpi_cards_clickable(client, owner_a, site_a1, section):
    client.force_login(owner_a)
    resp = client.get(reverse("dashboards:hub"), {"section": section})
    assert resp.status_code == 200
    html = resp.content.decode()
    drilldowns = _extract_drilldowns(html)
    if section == "assets":
        assert "mtbfModal" in html
        assert len(drilldowns) == 4
    else:
        assert len(drilldowns) >= 3
    _assert_all_links_ok(client, drilldowns)


def test_my_work_cockpit_kpi_cards_clickable(client, tech_a, site_a1):
    client.force_login(tech_a)
    resp = client.get(reverse("dashboards:my_work"))
    assert resp.status_code == 200
    html = resp.content.decode()
    drilldowns = _extract_drilldowns(html)
    assert len(drilldowns) == 5
    _assert_all_links_ok(client, drilldowns)


def test_incident_dashboard_kpi_cards_clickable(client, owner_a, site_a1):
    client.force_login(owner_a)
    resp = client.get(reverse("incidents:dashboard"))
    assert resp.status_code == 200
    links = _extract_kpi_links(resp.content.decode())
    assert len(links) >= 4
    _assert_all_links_ok(client, links)


def test_platform_overview_kpi_cards_clickable(client, platform_admin, org_a):
    client.force_login(platform_admin)
    resp = client.get(reverse("platform_admin:overview"))
    assert resp.status_code == 200
    links = _extract_kpi_links(resp.content.decode())
    assert len(links) == 4
    _assert_all_links_ok(client, links)


def test_portal_dashboard_kpi_cards_clickable(client, org_a, make_member):
    client_member = make_member(org_a, "client.kpi@alpha.test", "client_requester")
    PortalAccount.objects.create(organization=org_a, membership=client_member, is_enabled=True, company_name="Alpha Client")
    client.force_login(client_member.user)
    resp = client.get(reverse("portal:dashboard"))
    assert resp.status_code == 200
    links = _extract_kpi_links(resp.content.decode())
    assert len(links) == 6
    _assert_all_links_ok(client, links)


@pytest.mark.parametrize(
    "url_name,min_cards",
    [
        ("sites:list", 3),
        ("assets:list", 4),
        ("assets:hierarchy_hub", 4),
        ("assets:component_list", 4),
        ("incidents:list", 4),
        ("workorders:list", 8),
        ("maintenance:plans", 3),
        ("maintenance:due", 3),
        ("maintenance:history", 4),
        ("checklists:list", 4),
        ("checklists:inspections", 4),
        ("inventory:parts", 3),
        ("inventory:requests", 3),
        ("inventory:reservations", 3),
        ("inventory:stock", 2),
        ("sla:profiles", 3),
        ("sla:trackings", 4),
        ("sla:breaches", 3),
        ("contracts:agreements", 4),
        ("audit:list", 7),
        ("workspace:my_jobs", 4),
    ],
)
def test_module_pages_kpi_cards_clickable_and_filters_return_200(client, owner_a, site_a1, url_name, min_cards):
    client.force_login(owner_a)
    resp = client.get(reverse(url_name))
    assert resp.status_code == 200
    links = _extract_kpi_links(resp.content.decode())
    assert len(links) >= min_cards, f"{url_name}: expected >= {min_cards} clickable KPI cards, got {len(links)}"
    _assert_all_links_ok(client, links)
