from pathlib import Path

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse

from apps.tenancy import services as tenancy_services
from apps.ui.forms import normalize_phone_input, validate_phone_number

pytestmark = pytest.mark.django_db


def test_postel_phone_normalization_accepts_messy_formats():
    """Postel's law: harmless phone formatting noise normalizes cleanly before validation."""
    assert normalize_phone_input("tel:+91\u00a0 98765  43210") == "+91 98765 43210"
    assert validate_phone_number("tel: +91 98765 43210") == "+91 98765 43210"
    assert validate_phone_number("555.012.3456") == "555-012-3456"
    assert validate_phone_number("+1\u00a0(555)\u2013012\u20143456") == "+1 (555)-012-3456"

    with pytest.raises(ValidationError):
        validate_phone_number("123456")
    with pytest.raises(ValidationError):
        validate_phone_number("tel:call#9876543210")


def test_platform_org_delete_now_renders_poka_yoke_and_feedforward(client, platform_admin, org_a):
    """Poka-yoke & Feedforward: permanent org delete requires typing org name and names destructive CTA."""
    tenancy_services.schedule_organization_deletion(
        org_a,
        days=7,
        reason="End of contract verification",
        actor=platform_admin,
    )
    client.force_login(platform_admin)
    resp = client.get(reverse("platform_admin:organizations"))
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")

    assert 'id="fx-confirm-type-wrap"' in html
    assert 'id="fx-confirm-type-input"' in html
    assert f'data-confirm-type="{org_a.name}"' in html
    assert 'data-confirm-title="Permanently Delete Organization"' in html
    assert 'data-confirm-ok-label="Permanently Delete"' in html


def test_static_ux_assets_contain_expected_guards():
    """Verify static CSS/JS carry 300ms loader delay, goal-gradient start, snap, fling, and reduced-motion."""
    root = Path(__file__).resolve().parent.parent
    app_css = (root / "src/static/css/app.css").read_text(encoding="utf-8")
    wo_css = (root / "src/static/css/workorder.css").read_text(encoding="utf-8")
    app_js = (root / "src/static/js/app.js").read_text(encoding="utf-8")
    public_js = (root / "src/static/js/public.js").read_text(encoding="utf-8")

    assert "@keyframes fxLoaderGoalStart" in app_css
    assert ".htmx-request .fx-global-loader" not in app_css
    assert "@media (prefers-reduced-motion: reduce)" in app_css
    assert "@media (prefers-reduced-motion: reduce)" in wo_css

    assert "window.fxNormalizePhoneInput" in app_js
    assert "autofillFromIndiaPin" in app_js
    assert "300" in app_js
    assert ".offcanvas-end.show" in app_js

    assert "Math.round(projectedPos / step)" in public_js


def test_enterprise_ux_polish_and_accessibility_guards(client, owner_a):
    """Verify non-CLS floating stacked toasts, tabular figures, delayed button spinner, save pulse, and Fitts targets."""
    root = Path(__file__).resolve().parent.parent
    app_css = (root / "src/static/css/app.css").read_text(encoding="utf-8")
    wo_css = (root / "src/static/css/workorder.css").read_text(encoding="utf-8")
    app_js = (root / "src/static/js/app.js").read_text(encoding="utf-8")
    messages_html = (root / "src/templates/components/_messages.html").read_text(encoding="utf-8")
    base_html = (root / "src/templates/base.html").read_text(encoding="utf-8")

    # Visual stability + Sonner-style stacked floating toasts (no stale sticky in-flow override)
    assert "position: fixed;" in app_css
    assert "Toast Container Sticky Positioning" not in app_css
    assert "flex-direction: column-reverse;" in app_css
    assert 'data-toast-index="1"' in app_css
    assert "fxSyncToastStack" in app_js
    assert "textSpan.textContent = String(message)" in app_js
    assert "<script" not in messages_html

    # Tabular numerals across KPIs, tables, and workorder dialogs
    assert "font-variant-numeric: tabular-nums;" in app_css
    assert ".fx-app .table td" in app_css
    assert "font-variant-numeric: tabular-nums;" in wo_css

    # Stage focus scrim, sticky table headers, Fitts >= 44px mobile targets, and reduced motion guards
    assert "position: sticky;" in app_css
    assert "min-height: 44px;" in app_css
    assert "min-height: 44px;" in wo_css
    assert ".btn.is-submitting::before" in app_css
    assert ".fx-save-pulse" in app_css
    assert "fxClearSubmitting" in app_js
    assert 'aria-busy", "true"' in app_js
    assert "?v=4.8" in base_html and "?v=5.5" in base_html

    # Rendered shell still links bumped assets cleanly
    client.force_login(owner_a)
    resp = client.get("/app/")
    assert resp.status_code == 200
    html = resp.content.decode("utf-8")
    assert "app.css?v=4.8" in html
    assert "app.js?v=5.5" in html


def test_public_mobile_row_gutter_clamp_and_cache_buster(client):
    """DEF-002/003 regression: <=430px container-xl.px-4 clamps .row.g-5 gutter to prevent 383px overflow."""
    root = Path(__file__).resolve().parent.parent
    public_css = (root / "src/static/css/public.css").read_text(encoding="utf-8")
    assert ".container-xl.px-4 > .row.g-5" in public_css
    assert "--bs-gutter-x: 2rem;" in public_css
    assert "body.fx-public-site {\n  overflow-x: clip;\n}" in public_css

    for url in ("/resources/", "/contact-sales/"):
        r = client.get(url)
        assert r.status_code == 200
        assert "public.css?v=10.9" in r.content.decode("utf-8")
