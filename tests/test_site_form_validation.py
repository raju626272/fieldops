import json
import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings

from apps.sites.forms import SiteForm
from apps.sites.geo_data import build_geo_payload
from apps.sites.models import Site


def test_valid_site_creation_kerala():
    """Verify that a site with country India, state Kerala, city Kochi, and valid Kerala PIN code passes validation."""
    data = {
        "code": "PLANT-KL-01",
        "name": "Kochi Processing Facility",
        "description": "Marine and spice processing facility",
        "address": "Plot 14, Industrial Development Area, Kalamassery",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
        "contact_name": "Rajesh Kumar",
        "contact_email": "rajesh@kochi.example.com",
        "contact_phone": "+91 98765 43210",
    }
    form = SiteForm(data=data)
    assert form.is_valid(), f"Form errors: {form.errors}"
    cleaned = form.cleaned_data
    assert cleaned["code"] == "PLANT-KL-01"
    assert cleaned["state_region"] == "Kerala"
    assert cleaned["city"] == "Kochi"
    assert cleaned["postal_code"] == "682001"


def test_invalid_pincode_mismatch():
    """Verify that a Kerala site with a Karnataka PIN code (560001) fails with a descriptive validation error."""
    data = {
        "code": "PLANT-KL-02",
        "name": "Kochi Unit Secondary",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "560001",  # Karnataka prefix 56, invalid for Kerala (67, 68, 69)
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "postal_code" in form.errors
    err_msg = " ".join(form.errors["postal_code"])
    assert "Kerala" in err_msg or "match" in err_msg or "PIN" in err_msg


def test_invalid_site_code():
    """Verify that invalid characters in site code fail validation."""
    data = {
        "code": "plant@01!",
        "name": "Invalid Code Plant",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "code" in form.errors


def test_numeric_site_name_rejected():
    """Verify that site names consisting purely of digits are rejected."""
    data = {
        "code": "PLANT-03",
        "name": "12345678",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "name" in form.errors


def test_dynamic_choices_population():
    """Verify that when state_region is Kerala, Kerala cities are available in city choices."""
    form = SiteForm(initial={"country": "IN", "state_region": "Kerala"})
    city_choices = [c[0] for c in form.fields["city"].widget.choices]
    assert "Kochi" in city_choices
    assert "Thiruvananthapuram" in city_choices

def test_empty_country_initial_choices():
    """Verify that with no country selected, states and cities choices are both empty (only default prompts)."""
    form = SiteForm()
    state_choices = [c[0] for c in form.fields["state_region"].widget.choices]
    city_choices = [c[0] for c in form.fields["city"].widget.choices]
    assert state_choices == [""]
    assert city_choices == [""]


def test_country_selected_no_state_choices():
    """Verify that when Country is India but no State is selected, city choices is only the default prompt."""
    form = SiteForm(initial={"country": "IN"})
    state_choices = [c[0] for c in form.fields["state_region"].widget.choices]
    city_choices = [c[0] for c in form.fields["city"].widget.choices]
    assert "Andhra Pradesh" in state_choices
    assert "Karnataka" in state_choices
    assert city_choices == [""]  # No fallback cities!


def test_andhra_pradesh_cities_only():
    """Verify that selecting Andhra Pradesh provides ONLY Andhra Pradesh cities, not cities of other states."""
    form = SiteForm(initial={"country": "IN", "state_region": "Andhra Pradesh"})
    city_choices = [c[0] for c in form.fields["city"].widget.choices]
    # Check that Andhra Pradesh cities are present
    assert "Visakhapatnam" in city_choices
    assert "Vijayawada" in city_choices
    assert "Guntur" in city_choices
    assert "Nellore" in city_choices
    assert "Tirupati" in city_choices
    # Check that other states' cities are NOT present
    assert "Bengaluru" not in city_choices
    assert "Mumbai" not in city_choices
    assert "New Delhi" not in city_choices
    assert "Chennai" not in city_choices


def test_andhra_pradesh_city_mismatch_rejected():
    """Verify that selecting Andhra Pradesh as State but Bengaluru (Karnataka) as City fails validation."""
    data = {
        "code": "SITE-AP-01",
        "name": "Vizag Hub",
        "country": "IN",
        "state_region": "Andhra Pradesh",
        "city": "Bengaluru",
        "postal_code": "530001",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "city" in form.errors
    err = " ".join(form.errors["city"])
    assert "Bengaluru" in err


def test_andhra_pradesh_valid_site_accepted():
    """Verify that Andhra Pradesh with Visakhapatnam and matching PIN 530001 passes validation."""
    data = {
        "code": "SITE-AP-02",
        "name": "Vizag Logistics Center",
        "country": "IN",
        "state_region": "Andhra Pradesh",
        "city": "Visakhapatnam",
        "postal_code": "530001",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert form.is_valid(), f"Form errors: {form.errors}"
    assert form.cleaned_data["city"] == "Visakhapatnam"
    assert form.cleaned_data["state_region"] == "Andhra Pradesh"



def test_site_name_rejects_numbers():
    """Verify site names allow alphanumeric equipment labels (e.g. 'Plant 2') while rejecting pure-digit names."""
    base_data = {
        "code": "PLANT-KL-99",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
    }
    for valid_name in ["Head655", "Plant 1", "Plant 2", "Site 99", "Facility #2"]:
        form = SiteForm(data={**base_data, "name": valid_name})
        assert form.is_valid(), f"Expected {valid_name} to be valid: {form.errors}"

    form_bad = SiteForm(data={**base_data, "name": "12345"})
    assert not form_bad.is_valid()
    assert "name" in form_bad.errors
    assert "cannot contain numbers" in form_bad.errors["name"][0]


def test_contact_name_rejects_numbers():
    """Verify that contact names containing numbers are rejected."""
    data = {
        "code": "PLANT-KL-01",
        "name": "Kochi Processing Facility",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
        "contact_name": "Rajesh Kumar 123",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "contact_name" in form.errors
    assert "cannot contain numbers" in form.errors["contact_name"][0]


def test_contact_phone_rejects_letters():
    """Verify that contact phone containing letters is rejected."""
    data = {
        "code": "PLANT-KL-01",
        "name": "Kochi Processing Facility",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
        "contact_phone": "+91 98765 ABCDE",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "contact_phone" in form.errors
    assert "cannot contain letters" in form.errors["contact_phone"][0]


def test_city_rejects_numbers():
    """Verify that city names containing numbers are rejected."""
    data = {
        "code": "PLANT-KL-01",
        "name": "Kochi Processing Facility",
        "country": "IN",
        "state_region": "Kerala",
        "city": "Kochi 2",
        "postal_code": "682001",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert not form.is_valid()
    assert "city" in form.errors
    assert "cannot contain numbers" in form.errors["city"][0]


def test_arunachal_pradesh_cities_populated_and_valid():
    """All northeast Indian states including Arunachal Pradesh expose built-in cities and validate cleanly."""
    data = {
        "code": "PLANT-AR-01",
        "name": "Itanagar Hydro Plant",
        "country": "IN",
        "state_region": "Arunachal Pradesh",
        "city": "Itanagar",
        "postal_code": "791111",
        "timezone": "Asia/Kolkata",
    }
    form = SiteForm(data=data)
    assert form.is_valid(), f"Form errors: {form.errors}"
    city_values = [choice[0] for choice in form.fields["city"].widget.choices]
    for expected in ("Itanagar", "Naharlagun", "Pasighat"):
        assert expected in city_values
        assert expected in form.geo_payload["cities"]["Arunachal Pradesh"]


def test_custom_city_state_and_country_accepted_while_invalid_blocked():
    """Users can supply missing cities, custom states/regions, and valid 2-letter ISO countries safely."""
    # Missing city inside an Indian state (valid 79xxxx Arunachal Pradesh PIN)
    custom_city_form = SiteForm(data={
        "code": "PLANT-AR-ZIRO",
        "name": "Ziro Sub-Station",
        "country": "IN",
        "state_region": "Arunachal Pradesh",
        "city": "Ziro",
        "postal_code": "791120",
        "timezone": "Asia/Kolkata",
    })
    assert custom_city_form.is_valid(), f"Form errors: {custom_city_form.errors}"

    # Custom state/region + city under India
    custom_state_form = SiteForm(data={
        "code": "PLANT-IN-CUSTOM",
        "name": "Veraval Port Yard",
        "country": "IN",
        "state_region": "Saurashtra",
        "city": "Veraval",
        "postal_code": "362265",
        "timezone": "Asia/Kolkata",
    })
    assert custom_state_form.is_valid(), f"Form errors: {custom_state_form.errors}"

    # Custom country + custom state/region + custom city
    custom_country_form = SiteForm(data={
        "code": "PLANT-IE-01",
        "name": "Cork Pharma Plant",
        "country": "IE",
        "state_region": "Munster",
        "city": "Cork",
        "postal_code": "T12 ABC1",
        "timezone": "Europe/Dublin",
    })
    assert custom_country_form.is_valid(), f"Form errors: {custom_country_form.errors}"

    # Sentinel values and HTML/script payloads remain blocked
    sentinel_form = SiteForm(data={
        "code": "PLANT-BAD-01",
        "name": "Sentinel Test",
        "country": "__add_custom__",
        "state_region": "__add_custom__",
        "city": "<script>alert(1)</script>",
        "postal_code": "560001",
        "timezone": "Asia/Kolkata",
    })
    assert not sentinel_form.is_valid()
    assert "country" in sentinel_form.errors
    assert "state_region" in sentinel_form.errors
    assert "city" in sentinel_form.errors


@pytest.mark.django_db
def test_build_geo_payload_merges_org_custom_geos_with_tenant_isolation(org_a, org_b, make_site):
    """Org-saved custom countries/states/cities appear in subsequent geo payloads only for that tenant."""
    make_site(
        org_a,
        "SITE-IE-01",
        "Cork Facility",
        country="IE",
        state_region="Munster",
        city="Cork",
        postal_code="T12ABC",
        timezone="Europe/Dublin",
    )
    make_site(
        org_b,
        "SITE-NO-01",
        "Bergen Depot",
        country="NO",
        state_region="Vestland",
        city="Bergen",
        postal_code="5003",
        timezone="Europe/Oslo",
    )

    payload_a = build_geo_payload(org=org_a)
    codes_a = {item["code"] for item in payload_a["countries"]}
    assert "IE" in codes_a
    assert "Munster" in payload_a["states"]["IE"]
    assert "Cork" in payload_a["cities"]["Munster"]

    # Tenant B custom geo entries must never leak into Tenant A
    assert "NO" not in codes_a
    assert "Vestland" not in payload_a["states"].get("NO", [])
    assert "Bergen" not in payload_a["cities"].get("Vestland", [])


@pytest.mark.django_db
def test_site_create_views_render_geo_json_and_persist_custom_geo(client, owner_a, org_a):
    """Both full-page and HTMX site forms embed geo JSON and persist custom cities/states/countries."""
    client.force_login(owner_a)

    # Full-page /app/sites/new/ includes fx-site-geo-data JSON with Arunachal Pradesh cities
    page_resp = client.get("/app/sites/new/")
    assert page_resp.status_code == 200
    page_html = page_resp.content.decode("utf-8")
    match = re.search(r'<script id="fx-site-geo-data" type="application/json">(.*?)</script>', page_html, re.S)
    assert match is not None
    payload = json.loads(match.group(1))
    assert "Arunachal Pradesh" in payload["states"]["IN"]
    assert "Itanagar" in payload["cities"]["Arunachal Pradesh"]

    # HTMX modal /app/sites/new/ also includes fx-site-geo-data JSON
    modal_resp = client.get("/app/sites/new/", HTTP_HX_REQUEST="true")
    assert modal_resp.status_code == 200
    assert 'id="fx-site-geo-data"' in modal_resp.content.decode("utf-8")

    # POST full-page with custom Indian city (Ziro in Arunachal Pradesh)
    post_resp = client.post("/app/sites/new/", {
        "code": "FN-PLANT-01",
        "name": "FieldNS",
        "address": "plot no 666",
        "country": "IN",
        "state_region": "Arunachal Pradesh",
        "city": "Ziro",
        "postal_code": "791120",
        "timezone": "Asia/Kolkata",
    })
    assert post_resp.status_code == 302
    created = Site.objects.get(organization=org_a, code="FN-PLANT-01")
    assert created.state_region == "Arunachal Pradesh"
    assert created.city == "Ziro"

    # Subsequent form render for org_a exposes newly added city "Ziro" automatically
    next_html = client.get("/app/sites/new/").content.decode("utf-8")
    next_match = re.search(r'<script id="fx-site-geo-data" type="application/json">(.*?)</script>', next_html, re.S)
    assert next_match is not None
    next_payload = json.loads(next_match.group(1))
    assert "Ziro" in next_payload["cities"]["Arunachal Pradesh"]

    # POST HTMX modal with custom country/state/city
    htmx_post = client.post("/app/sites/new/", {
        "code": "IE-SITE-01",
        "name": "Cork Hub",
        "country": "IE",
        "state_region": "Munster",
        "city": "Cork",
        "postal_code": "T12ABC",
        "timezone": "Europe/Dublin",
    }, HTTP_HX_REQUEST="true")
    assert htmx_post.status_code == 204
    created_ie = Site.objects.get(organization=org_a, code="IE-SITE-01")
    assert created_ie.country == "IE"
    assert created_ie.state_region == "Munster"
    assert created_ie.city == "Cork"


def test_app_js_custom_geo_controls_and_full_page_support():
    """Verify app.js wires custom geo adders for both full-page and modal site forms without legacy overrides."""
    app_js = (Path(django_settings.BASE_DIR) / "static" / "js" / "app.js").read_text(encoding="utf-8")
    assert "findSiteForms(" in app_js
    assert "#fx-site-geo-data" in app_js
    assert "__add_custom__" in app_js
    assert "+ Add Country..." in app_js
    assert "+ Add State / Region..." in app_js
    assert "+ Add City..." in app_js
    assert "// Global Delegated Country-to-State" not in app_js
