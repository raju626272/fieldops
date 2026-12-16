import inspect
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.exceptions import DomainError
from apps.files import services as files
from apps.portal.models import PortalAccount
from apps.rbac import services as rbac
from apps.rbac.models import Role
from apps.sites.models import Site
from apps.tenancy.models import Membership
from apps.ui import utils as ui_utils
from apps.workorders.models import WorkOrder

PNG = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15\xc4\x89"
    b"\x00\x00\x00\rIDATx\x9cc\xf8\xff\xff?\x00\x05\xfe\x02\xfe\xa7\x9a\xa0\xa0\x00\x00\x00\x00IEND\xaeB`\x82"
)


@pytest.mark.django_db
def test_workspace_drawer_escapes_domain_error_message(client, org_a, owner_a):
    site = Site.objects.create(organization=org_a, name="Plant Escape", code="PE-01", status=Site.Status.ACTIVE)
    wo = WorkOrder.objects.create(
        organization=org_a,
        site=site,
        order_number="WO-XSS-001",
        title="Inspect Relay",
        work_type="CORRECTIVE",
        status="ASSIGNED",
    )
    client.force_login(owner_a)
    payload = "<script>alert('xss')</script>"
    with patch("apps.workspace.services.get_drawer_summary", side_effect=DomainError(payload)):
        resp = client.get(reverse("workspace:drawer", args=[wo.pk]))

    assert resp.status_code == 403
    body = resp.content.decode("utf-8")
    assert payload not in body
    assert "&lt;script&gt;alert(&#x27;xss&#x27;)&lt;/script&gt;" in body


@pytest.mark.django_db
def test_files_download_rejects_query_param_jwt_allows_bearer_header(client, org_a, owner_a, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    role_a = Role.objects.unscoped().filter(organization=org_a).first()
    att = files.attach(SimpleUploadedFile("doc.png", PNG), target=role_a, organization=org_a, user=owner_a)
    token = str(RefreshToken.for_user(owner_a).access_token)
    download_url = reverse("files:download", args=[att.pk])

    # Query-string ?token= must NOT authenticate downloads (leaks JWTs in logs/Referrer/history)
    query_resp = client.get(f"{download_url}?token={token}")
    assert query_resp.status_code in (302, 401, 403)

    # Authorization: Bearer header remains supported
    bearer_resp = client.get(download_url, HTTP_AUTHORIZATION=f"Bearer {token}")
    assert bearer_resp.status_code == 200
    list(bearer_resp.streaming_content)


@pytest.mark.django_db
def test_runtime_helpers_contain_no_mock_introspection(org_a, owner_a, make_member):
    from types import SimpleNamespace

    for mod in (ui_utils, rbac):
        src = inspect.getsource(mod)
        assert "unittest.mock" not in src
        assert "is_client_mock" not in src
        assert "is_owner_mock" not in src
        assert "Mocked / non-DB membership fallback" not in src
        assert '"_is_client"' not in src
        assert '"_is_owner"' not in src

    owner_membership = Membership.objects.get(organization=org_a, user=owner_a)
    tech_membership = make_member(org_a, "tech-nomock@alpha.test", "technician")
    client_membership = make_member(org_a, "client-nomock@alpha.test", "client_requester")
    PortalAccount.objects.create(organization=org_a, membership=client_membership, company_name="Client Co")

    assert rbac.is_owner(owner_membership) is True
    assert rbac.is_owner(tech_membership) is False
    assert ui_utils.is_client_membership(owner_membership) is False
    assert ui_utils.is_client_membership(client_membership) is True
    assert ui_utils.is_technician_membership(tech_membership) is True

    # Non-DB / mock objects must fail closed instead of triggering non-DB fallbacks
    fake_client = SimpleNamespace(
        pk="fake-id",
        organization_id=org_a.pk,
        user=SimpleNamespace(email="client.requester@fake.test"),
        portal_account=SimpleNamespace(is_enabled=True),
    )
    assert ui_utils.is_client_membership(fake_client) is False
    assert ui_utils.is_technician_membership(fake_client) is False
    assert ui_utils.is_client_membership(Membership(organization=org_a)) is False
    assert ui_utils.is_technician_membership(Membership(organization=org_a)) is False


@pytest.mark.django_db
def test_api_docs_and_redoc_are_self_hosted_with_strict_nonce_csp(client):
    for route, marker in (("/api/v1/docs/", b"swagger-ui"), ("/api/v1/redoc/", b"redoc")):
        resp = client.get(route)
        assert resp.status_code == 200
        csp = resp["Content-Security-Policy"]
        body = resp.content.decode("utf-8")
        assert "cdn.jsdelivr.net" not in csp
        assert "script-src 'self' 'nonce-" in csp
        assert "'unsafe-inline'" not in csp.split("style-src")[0]
        assert "cdn.jsdelivr.net" not in body
        assert "fonts.googleapis.com" not in body
        assert marker in resp.content.lower()


@pytest.mark.django_db
def test_robots_txt_plain_text_and_api_cors_and_session_httponly(client, settings):
    robots = client.get("/robots.txt")
    assert robots.status_code == 200
    assert robots["Content-Type"].startswith("text/plain")
    assert "User-agent: *" in robots.content.decode("utf-8")
    assert "<form" not in robots.content.decode("utf-8").lower()
    assert not robots.cookies

    api_resp = client.get("/api/v1/schema/", HTTP_ORIGIN="https://evil.example")
    assert api_resp.status_code == 200
    assert "Access-Control-Allow-Origin" not in api_resp
    assert settings.SESSION_COOKIE_HTTPONLY is True


@pytest.mark.django_db
def test_login_next_param_sanitizes_xss_and_external_urls(client, owner_a):
    from tests.conftest import PASSWORD

    owner_a.set_password(PASSWORD)
    owner_a.save()

    for payload in ('"><script>alert(1)</script>', "https://evil.com/phish", "//evil.com/phish"):
        resp = client.get("/accounts/login/", {"next": payload})
        body = resp.content.decode("utf-8")
        assert resp.status_code == 200
        assert "<script>alert(1)</script>" not in body
        assert "evil.com" not in body
        assert '<input type="hidden" name="next" value="/app/">' in body

    safe_resp = client.get("/accounts/login/", {"next": "/app/work-orders/?tab=parts"})
    assert '<input type="hidden" name="next" value="/app/work-orders/?tab=parts">' in safe_resp.content.decode("utf-8")


@pytest.mark.django_db
def test_web_login_per_ip_throttle_blocks_repeated_invalid_syntax_attempts(client, settings):
    from apps.accounts.views import _WEB_LOGIN_FALLBACK_CACHE

    _WEB_LOGIN_FALLBACK_CACHE.clear()
    settings.WEB_LOGIN_IP_FAILURE_LIMIT = 5
    try:
        for i in range(4):
            r = client.post(
                "/accounts/login/",
                {"username": f"not-an-email-{i}", "password": "wrong"},
                REMOTE_ADDR="198.51.100.42",
            )
            assert r.status_code == 200

        blocked = client.post(
            "/accounts/login/",
            {"username": "not-an-email-5", "password": "wrong"},
            REMOTE_ADDR="198.51.100.42",
        )
        assert blocked.status_code == 429

        # Different client IP remains unaffected
        other = client.post(
            "/accounts/login/",
            {"username": "not-an-email-0", "password": "wrong"},
            REMOTE_ADDR="198.51.100.99",
        )
        assert other.status_code == 200
    finally:
        _WEB_LOGIN_FALLBACK_CACHE.clear()
