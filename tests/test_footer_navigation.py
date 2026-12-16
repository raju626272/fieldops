import xml.etree.ElementTree as ET

import pytest
from django.test import RequestFactory
from django.urls import resolve, reverse

from apps.ui import views


def test_footer_urls_reverse_and_resolve():
    """Verify that all dedicated routes reverse to correct URLs and resolve to distinct views."""
    url_view_map = [
        ("ui:public_contact_sales", "/contact-sales/", views.public_contact_sales),
        ("ui:public_privacy_policy", "/legal/privacy-policy/", views.public_privacy_policy),
        ("ui:public_terms_of_service", "/legal/terms-of-service/", views.public_terms_of_service),
        ("ui:public_disclaimer", "/legal/disclaimer/", views.public_disclaimer),
        ("ui:public_cookie_policy", "/legal/cookie-policy/", views.public_cookie_policy),
    ]

    for url_name, expected_path, expected_view in url_view_map:
        reversed_url = reverse(url_name)
        assert reversed_url == expected_path, f"URL {url_name} reversed to {reversed_url}, expected {expected_path}"
        match = resolve(expected_path)
        assert match.func == expected_view, f"Path {expected_path} resolved to {match.func}, expected {expected_view}"


def test_backward_compatible_aliases():
    """Verify legacy URL patterns resolve properly without breaking older links."""
    assert resolve("/contact/").url_name == "public_contact"
    assert resolve("/legal/terms-and-conditions/").func == views.public_terms_of_service


def test_careers_completely_removed():
    """Verify careers URL cannot be resolved or reversed, and is not in navigation."""
    from django.template.loader import render_to_string
    from django.urls.exceptions import NoReverseMatch, Resolver404

    with pytest.raises(Resolver404):
        resolve("/careers/")

    with pytest.raises(NoReverseMatch):
        reverse("ui:public_careers")

    rendered = render_to_string("public/base_public.html", {"active_page": "home"})
    assert "careers" not in rendered.lower()


def test_sitemap_resolves_and_renders():
    """Verify sitemap URL resolves to public_sitemap and renders successfully."""
    match = resolve("/sitemap/")
    assert match.func == views.public_sitemap
    rf = RequestFactory()
    req = rf.get("/sitemap/")
    resp = views.public_sitemap(req)
    assert resp.status_code == 200


def test_each_page_renders_unique_dedicated_content():
    """Verify each page renders its own unique title, content, and headings."""
    rf = RequestFactory()

    pages = {
        "contact_sales": {
            "req": rf.get("/contact-sales/"),
            "view": views.public_contact_sales,
            "must_contain": [
                "Let&rsquo;s Start a",
                "Conversation",
                "support@fieldopsnexus.com",
                "Business Conversations That Matter",
            ],
            "must_not_contain": [
                "Cookie &amp; Session Management Policy",
                "Open Positions",
                "General Information &amp; Decision-Support Disclaimer",
            ],
        },
        "privacy_policy": {
            "req": rf.get("/legal/privacy-policy/"),
            "view": views.public_privacy_policy,
            "must_contain": [
                "Privacy Policy &amp; Data Protection",
                "Information Collection and Usage",
                "Data Protection and Security",
                "Data Retention and Decommissioning",
                "User Privacy Rights &amp; Regulatory Compliance",
                "privacy@fieldopsnexus.com",
            ],
            "must_not_contain": [
                "Open Positions",
                "Enterprise Sales Inquiry",
            ],
        },
        "terms_of_service": {
            "req": rf.get("/legal/terms-of-service/"),
            "view": views.public_terms_of_service,
            "must_contain": [
                "Terms of Service &amp; Agreement",
                "Acceptance of Terms &amp; Governance",
                "Platform Usage Conditions &amp; Licensing",
                "User Responsibilities &amp; Acceptable Use",
                "Account and Access Policies",
                "Limitations of Liability",
            ],
            "must_not_contain": [
                "What Cookies Are",
                "Senior Systems Architect",
            ],
        },
        "disclaimer": {
            "req": rf.get("/legal/disclaimer/"),
            "view": views.public_disclaimer,
            "must_contain": [
                "Enterprise System Disclaimer",
                "General Information &amp; Decision-Support Disclaimer",
                "Platform Availability &amp; Maintenance Windows",
                "Accuracy of Information &amp; Field Telemetry",
                "Third-Party Services &amp; Integrations",
                "90-calendar-day evaluation gate",
            ],
            "must_not_contain": [
                "Open Positions",
                "What Cookies Are",
            ],
        },
        "cookie_policy": {
            "req": rf.get("/legal/cookie-policy/"),
            "view": views.public_cookie_policy,
            "must_contain": [
                "Cookie &amp; Session Policy",
                "What Cookies Are",
                "Types of Cookies Used on FieldOps Nexus",
                "sessionid",
                "csrftoken",
                "Cookie Preferences &amp; Browser Management",
            ],
            "must_not_contain": [
                "Senior Systems Architect",
                "Enterprise Sales Inquiry",
            ],
        },
    }

    rendered_contents = {}
    for key, spec in pages.items():
        resp = spec["view"](spec["req"])
        assert resp.status_code == 200, f"Page {key} returned status {resp.status_code}"
        content = resp.content.decode("utf-8")
        rendered_contents[key] = content

        for item in spec["must_contain"]:
            assert item in content, f"Page {key} missing expected content: '{item}'"

        for item in spec["must_not_contain"]:
            assert item not in content, f"Page {key} improperly contained content from other pages: '{item}'"

    # Verify no two pages have identical content
    page_keys = list(rendered_contents.keys())
    for i in range(len(page_keys)):
        for j in range(i + 1, len(page_keys)):
            k1, k2 = page_keys[i], page_keys[j]
            assert rendered_contents[k1] != rendered_contents[k2], f"Pages {k1} and {k2} have identical content!"


def test_footer_contains_all_dedicated_links():
    """Verify base_public footer includes dedicated links with correct paths."""
    from django.template.loader import render_to_string
    rendered_footer = render_to_string("public/base_public.html", {"active_page": "home"})

    expected_links = [
        'href="/contact-sales/"',
        'href="/legal/privacy-policy/"',
        'href="/legal/terms-of-service/"',
        'href="/legal/disclaimer/"',
        'href="/legal/cookie-policy/"',
    ]

    for link in expected_links:
        assert link in rendered_footer, f"Footer missing expected link: {link}"

    # Careers must NOT be in footer
    assert 'href="/careers/"' not in rendered_footer
    assert "careers" not in rendered_footer.lower()


def test_sitemap_xml_returns_valid_deterministic_urlset(client):
    """Verify /sitemap.xml returns valid, deterministic XML with static and catalog routes."""
    resp = client.get("/sitemap.xml")
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith("application/xml")

    root = ET.fromstring(resp.content)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    locs = [el.text for el in root.findall("sm:url/sm:loc", ns)]

    expected_paths = [
        "/",
        "/features/",
        "/product/",
        "/solutions/",
        "/platform/",
        "/resources/",
        "/about/",
        "/contact-sales/",
        "/sitemap/",
        "/legal/privacy-policy/",
        "/legal/terms-of-service/",
        "/legal/disclaimer/",
        "/legal/cookie-policy/",
        "/product/asset-management/",
        "/solutions/manufacturing/",
        "/platform/work-order-management/",
    ]
    for path in expected_paths:
        assert f"http://testserver{path}" in locs

    # Deterministic across repeated requests (catalog sets are sorted)
    resp2 = client.get("/sitemap.xml")
    assert resp.content == resp2.content


def test_sitemap_html_uses_dedicated_template_and_seo_meta(client):
    """Verify /sitemap/ renders dedicated public/sitemap.html with canonical and OG metadata."""
    resp = client.get("/sitemap/")
    assert resp.status_code == 200
    assert "public/sitemap.html" in [t.name for t in resp.templates]
    html = resp.content.decode("utf-8")
    assert '<meta name="description"' in html
    assert '<link rel="canonical" href="http://testserver/sitemap/" />' in html
    assert '<meta property="og:title"' in html


def test_robots_txt_declares_sitemap_and_allows_public_platform(client):
    """Verify /robots.txt allows public pages, protects admin/app paths, and advertises Sitemap."""
    resp = client.get("/robots.txt")
    assert resp.status_code == 200
    body = resp.content.decode("utf-8")
    assert "Allow: /" in body
    assert "Disallow: /app/" in body
    assert "Disallow: /api/" in body
    assert "Disallow: /admin/" in body
    assert "Disallow: /accounts/" in body
    assert "Disallow: /platform/organizations/" in body
    assert "Disallow: /platform/\n" not in body
    assert "Sitemap: http://testserver/sitemap.xml" in body


@pytest.mark.django_db
def test_public_and_auth_pages_seo_tags_preserve_lcp_optimizations(client):
    """Verify landing/detail SEO tags work cleanly without breaking LCP image preload or showcase video."""
    landing = client.get("/")
    assert landing.status_code == 200
    landing_html = landing.content.decode("utf-8")
    assert '<meta name="description"' in landing_html
    assert '<link rel="canonical" href="http://testserver/" />' in landing_html
    assert 'property="og:image" content="http://testserver/static/images/fieldops-nexus-horizontal.webp"' in landing_html
    assert 'rel="preload" as="image"' in landing_html
    assert 'fetchpriority="high"' in landing_html
    assert 'preload="auto"' in landing_html
    assert 'class="fx-showcase-video"' in landing_html

    detail = client.get("/product/asset-management/")
    assert detail.status_code == 200
    detail_html = detail.content.decode("utf-8")
    assert '<link rel="canonical" href="http://testserver/product/asset-management/" />' in detail_html
    assert 'property="og:title"' in detail_html

    features = client.get("/features/")
    product = client.get("/product/")
    assert features.status_code == 200
    assert product.status_code == 200
    assert '<link rel="canonical" href="http://testserver/features/" />' in features.content.decode("utf-8")
    assert '<link rel="canonical" href="http://testserver/product/" />' in product.content.decode("utf-8")

    login_page = client.get("/accounts/login/")
    assert login_page.status_code == 200
    login_html = login_page.content.decode("utf-8")
    assert '<meta name="robots" content="noindex, nofollow" />' in login_html


@pytest.mark.django_db
def test_landing_page_cta_and_public_ui_bug_guards(client):
    """Verify landing CTA links render and public static JS/CSS include reveal, mega-menu, and header fixes."""
    from pathlib import Path

    from django.conf import settings as django_settings

    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "fx-standard-cta" in html
    assert 'href="/platform/"' in html
    assert 'href="/contact-sales/"' in html

    static_root = Path(django_settings.BASE_DIR) / "static"
    public_js = (static_root / "js" / "public.js").read_text(encoding="utf-8")
    assert "openTriggerMode" in public_js
    assert "revealVisibleOrAbove" in public_js
    assert "FieldOps Nexus — Field Service Management Platform" not in public_js

    public_css = (static_root / "css" / "public.css").read_text(encoding="utf-8")
    assert "rgba(7, 20, 38, 0.94)" in public_css
    assert "object-fit: fill;" not in public_css

