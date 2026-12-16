# Shell UI, Public Website & Navigation Registry (`apps.ui`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Provides the public marketing/onboarding pages, SEO routes, application shell (`shell.html`), dynamic permission-filtered sidebar registry, global search, and safe UI utilities/template tags.

---

## 1. Responsibilities & Core Architecture

* **Public Catalog, SEO & Onboarding (`public_catalog.py`, `models.py`, `views.py`, `forms.py`):** Serves the landing page (`/`), product/solutions/modules/resources/legal pages, `/sitemap/`, deterministic XML `/sitemap.xml`, and `/client-register/` (`ClientOnboardingRequest`).
* **Permission-Filtered Shell (`context_processors.py`, `navigation.py`, `navigation_items.py`):** Dynamically builds sidebar sections (`shell()`) from per-module `navigation.py` items filtered by the active membership's RBAC permissions, strictly isolating Platform Super Admin (`/platform/`) and Client Portal (`/app/portal/`) navigation.
* **Fail-Closed Membership Utilities (`utils.py`):** `is_technician_membership` and `is_client_membership` operate exclusively on persisted DB `Membership` records (`_is_db_membership`) and fail closed (`False`) on invalid or non-DB inputs.
* **XSS-Safe Tags & Inline SVGs (`templatetags/ui_tags.py`):** Renders inline SVG icons (`{% icon %}`), status pills, sorting controls, and HTML-escaped breadcrumbs (`hierarchy_trail` via `format_html_join`).

---

## 2. Models & Schema (`1` migration)

| Model | DB Table | Key Fields |
|---|---|---|
| `ClientOnboardingRequest` | `ui_clientonboardingrequest` | `company_name`, `contact_name`, `email`, `phone`, `industry`, `message`, `status` |

---

## 3. Package Layout & Routes

* **Source (`src/apps/ui/`):** `views.py`, `urls.py`, `context_processors.py`, `navigation.py`, `navigation_items.py`, `mixins.py`, `pagination.py`, `public_catalog.py`, `utils.py`, `forms.py`, `models.py`, `templatetags/ui_tags.py`.
* **Templates:** `src/templates/ui/` (`home.html`, `choose_org.html`, `form_page.html`, `_search_results.html`), plus shared layouts/pages under `src/templates/public/`, `src/templates/components/`, and `src/templates/errors/`.
* **Public Routes:** `/`, `/about/`, `/features/`, `/modules/`, `/modules/<str:module_id>/`, `/platform/`, `/platform/<str:module_id>/`, `/product/`, `/product/<slug:slug>/`, `/solutions/`, `/solutions/<slug:slug>/`, `/resources/`, `/contact-sales/`, `/client-register/`, `/register/`, `/legal/<slug:slug>/`, `/sitemap/`, `/sitemap.xml`
* **App Shell Routes:** `/app/`, `/app/choose-organization/`, `/app/switch-organization/`, `/app/search/`

---

## 4. Verification

```bash
python -m pytest tests/test_ui.py tests/test_ui_actions.py tests/test_ui_icons_svg.py tests/test_sidebar_navigation_prd.py tests/test_footer_navigation.py tests/test_security_audit_remediation.py -v
```
Related docs: [ARCHITECTURE.md](../../../docs/ARCHITECTURE.md), [DEVELOPMENT_RULES.md](../../../docs/DEVELOPMENT_RULES.md).
