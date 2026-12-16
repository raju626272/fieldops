# FON-M05: Incidents & Service Requests (`apps.incidents`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns failure reporting, service-request intake, duplicate request detection, severity/impact triage, equipment downtime logging, comments/evidence, and conversion to Work Orders (M06).

---

## 1. Responsibilities & Core Architecture

* **State Machine (`workflow.py`, `services.py`):** Enforces `NEW` $\rightarrow$ `TRIAGED` $\rightarrow$ `APPROVED` / `REJECTED` $\rightarrow$ `WORK_ORDER_CREATED` $\rightarrow$ `IN_SERVICE` $\rightarrow$ `RESOLVED` $\rightarrow$ `CONFIRMED` $\rightarrow$ `CLOSED` (with controlled reopen back to `APPROVED`). System hooks (`on_work_order_*`) keep request state synchronized with linked M06 work orders without duplicating work-order logic.
* **Duplicate Detection & Downtime:** Detects similar open requests on the same asset (`find_duplicate_incidents`, `link_duplicate_request`); records open/closed `Downtime` intervals supporting MTTR/MTBF calculations in M14.
* **Client Integration:** Serves as the single authoritative intake store for both internal staff and M13 Client Portal requests (`reported_by`).

---

## 2. Models & Schema (`7` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `ServiceRequest` | `incidents_servicerequest` | Incident / Service Request (`INC-`/`SR-`, `severity`, `service_impact`, `status`, `asset`) |
| `Downtime` | `incidents_downtime` | One-to-one failure outage window (`started_at`, `ended_at`) |
| `ServiceRequestHistory` | `incidents_servicerequesthistory` | Append-only state transition & action log |
| `ServiceRequestComment` | `incidents_servicerequestcomment` | Request timeline comments (internal/client visibility filtering) |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/incidents/`):** `models.py`, `workflow.py`, `services.py`, `selectors.py`, `forms.py`, `views.py`, `dashboard_views.py`, `api_views.py`, `urls.py`, `permissions.py`, `navigation.py`, management command `seed_m05_demo`.
* **Templates (`src/templates/incidents/`):** `list.html`, `detail.html`, `create.html`, `edit.html`, `dashboard.html`, `_duplicate_card.html`.
* **Web UI Routes:** `/app/incidents/` (`new/`, `check-duplicate/`, `dashboard/`, `<id>/`, `<id>/edit/`, `<id>/transition/<action>/`, `<id>/create-work-order/`, `<id>/downtime/`, `<id>/evidence/`, `<id>/comments/`)
* **REST API Routes:** `/api/v1/service-requests/` (aliases `/api/v1/incidents/`, `/api/v1/requests/`): list/create/update plus `/check-duplicate/`, `/{id}/link-duplicate/`, `/{id}/transition/`, `/{id}/downtime/`, `/{id}/evidence/`, `/{id}/history/`, `/{id}/comments/`
* **Permissions (site-scoped):** `incident.view`, `incident.view_assigned`, `incident.view_owned`, `incident.create`, `incident.report_owned`, `incident.update`, `incident.triage`, `incident.approve`, `incident.confirm`, `incident.close`, `incident.attach`, `incident.downtime.manage`.

---

## 4. Verification

```bash
python -m pytest tests/test_incidents.py tests/test_incident_comments.py tests/test_incident_dashboard.py -v
```
Related docs: [M05_INCIDENT_BREAKDOWN.md](../../../docs/modules/M05_INCIDENT_BREAKDOWN.md), [FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md](../../../docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md).
