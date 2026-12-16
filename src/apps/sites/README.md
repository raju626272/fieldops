# FON-M01: Site & Location Master (`apps.sites`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns physical operating sites, nested building/zone/service-area location trees, operating calendars, holidays, site escalation contacts, and site shift definitions.

---

## 1. Responsibilities & Core Architecture

* **Site Lifecycle (`workflow.py`, `services.py`):** Maintains `ACTIVE`/`INACTIVE` sites with case-insensitive unique organization codes; sites are never hard-deleted and cannot be deactivated while non-terminal assets exist (`active_asset_count`).
* **Location Tree (`Zone`):** Parent-child tree (`BUILDING`, `ZONE`, `SERVICE_AREA`) enforced up to depth 6 within a single site (`validate_zone_parent`).
* **Calendars & Contacts:** Multiple `OperatingCalendar` schedules per site (one default), `CalendarHoliday` entries, `SiteContact` escalation hierarchy, and site `Shift` windows.
* **Development Seeding:** Hosts `python manage.py seed_dev_demo` (creates demo tenant `Demo Organization`, demo sites `PUNE-1` and `MUM-1`, sample zones/calendars/contacts, and local demo users).

---

## 2. Models & Schema (`4` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `Site` | `sites_site` | Facility master (`code`, `name`, `timezone`, `status`, address, primary contact) |
| `Zone` | `sites_zone` | Hierarchical location (`BUILDING` \| `ZONE` \| `SERVICE_AREA`, max depth 6) |
| `OperatingCalendar` | `sites_operatingcalendar` | Working days/hours or 24x7 schedule per site |
| `CalendarHoliday` | `sites_calendarholiday` | Non-working dates bound to an `OperatingCalendar` |
| `SiteContact` | `sites_sitecontact` | Ordered site escalation contacts |
| `Shift` | `sites_shift` | Site operating shift templates |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/sites/`):** `models.py`, `workflow.py`, `services.py`, `selectors.py`, `geo_data.py`, `forms.py`, `views.py`, `api_views.py`, `urls.py`, `permissions.py`, `navigation.py`, management command `seed_dev_demo`.
* **Templates (`src/templates/sites/`):** `list.html`, `detail.html`, `_site_modal.html`, `_zone_modal.html`.
* **Web UI Routes:** `/app/sites/`, `/app/sites/new/`, `/app/sites/<uuid:pk>/`, `/app/sites/<uuid:pk>/edit/`, `/app/sites/<uuid:pk>/deactivate/`, `/app/sites/<uuid:pk>/locations/new/`, `/app/sites/<uuid:pk>/calendars/new/`, `/app/sites/<uuid:pk>/contacts/new/`, `/app/locations/<uuid:pk>/{edit,status}/`, `/app/calendars/<uuid:pk>/{edit,delete,holidays}/`, `/app/contacts/<uuid:pk>/edit/`
* **REST API Routes:** `/api/v1/sites/` (`/{id}/tree/`, `/{id}/deactivate/`, `/{id}/reactivate/`), `/api/v1/zones/` (`/{id}/deactivate/`, `/{id}/reactivate/`), `/api/v1/calendars/`, `/api/v1/calendar-holidays/`, `/api/v1/site-contacts/` (alias `/api/v1/contacts/`), `/api/v1/shifts/`
* **Permissions:** `site.create` (org-wide); `site.view`, `site.update`, `site.deactivate`, `site.contact.manage`, `zone.{view,create,update,deactivate}`, `calendar.{view,create,update,delete}` (site-scoped).

---

## 4. Verification

```bash
python -m pytest tests/test_sites.py tests/test_sites_ui.py tests/test_site_form_validation.py tests/test_shifts.py -v
```
Related docs: [M01_SITE_LOCATION.md](../../../docs/modules/M01_SITE_LOCATION.md), [DOMAIN_MODEL.md](../../../docs/DOMAIN_MODEL.md).
