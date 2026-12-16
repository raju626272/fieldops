# FON-M06: Work Order Management & Dispatch (`apps.workorders`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns the authoritative Work Order execution lifecycle, technician assignment conflict validation, labor/material/evidence logging, closure approval, and M08/M09 closure gates.

---

## 1. Responsibilities & Core Architecture

* **Work Order Lifecycle (`workflow.py`, `services.py`):** Enforces server-validated transitions `DRAFT` $\rightarrow$ `PLANNED` $\rightarrow$ `ASSIGNED` $\rightarrow$ `DISPATCHED` $\rightarrow$ `IN_PROGRESS` $\leftrightarrow$ `ON_HOLD` $\rightarrow$ `COMPLETED` $\rightarrow$ `SUPERVISOR_REVIEW` $\rightarrow$ `CLOSED` (or `CANCELLED` pre-start, plus rework back to `IN_PROGRESS`).
* **Assignment & Conflict Checks (`assignment_rules.py`, `services.py`):** Validates technician active status, site permission (`work_order.start`), shift compatibility, and overlapping planned windows (`WorkOrderAssignment`).
* **Closure Quality Gates (`services.py`, `checklist_adapter.py`):** Enforces resolution notes, labor entries, evidence attachments (for corrective/installation), M08 completed required checklists & resolved findings, and M09 reconciled spare parts before closure (`ClosureApproval`, `WorkOrderSignoff`).

---

## 2. Models & Schema (`31` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `WorkOrder` | `workorders_workorder` | Authoritative WO (`WO-`, `work_type`, `priority`, `status`, planned window, source ref) |
| `WorkOrderAssignment` | `workorders_workorderassignment` | Assignment & dispatch history |
| `WorkOrderEvent` | `workorders_workorderevent` | Append-only state transition/audit timeline |
| `WorkOrderLabor` | `workorders_workorderlabor` | Technician labor hours logged (`0 < h <= 24`) |
| `WorkOrderMaterial` | `workorders_workordermaterial` | Material usage (linked to `inventory.WorkOrderPart` or free-text) |
| `WorkOrderEvidence` | `workorders_workorderevidence` | Linked execution evidence (`files.Attachment`) |
| `ClosureApproval` | `workorders_closureapproval` | Supervisor review & closure approval record |
| `WorkOrderSignoff` | `workorders_workordersignoff` | Technician/customer digital sign-off record |
| `TechnicianProfile` | `workorders_technicianprofile` | Work-order module technician capability metadata |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/workorders/`):** `models.py`, `workflow.py`, `assignment_rules.py`, `checklist_adapter.py`, `services.py`, `selectors.py`, `serializers.py`, `forms.py`, `views.py`, `ui_views.py`, `api_views.py`, `urls.py`, `urls_ui.py`, `permissions.py`, `navigation.py`, `admin.py`, management command `seed_workorders`.
* **Templates:** `src/templates/workorder/` (`detail.html`, `list.html`, `form.html`, `action.html`, `mine.html`, `schedule.html`, partials + `tabs/*`) and `src/templates/workorders/` (`list.html`, `detail.html`).
* **Web UI Routes:** `/app/work-orders/` (`new/`, `mine/`, `schedule/`, `<id>/`, `<id>/edit/`, `<id>/<operation>/`, `<id>/tabs/<tab>/`, `<id>/checklist/execute/`)
* **REST API Routes:** `/api/v1/work-orders/` (alias `/api/v1/workorders/`): CRUD + `plan/`, `assign/`, `reassign/`, `dispatch/`, `start/`, `hold/`, `resume/`, `complete/`, `submit-for-review/`, `review/`, `close/`, `return-for-rework/`, `cancel/`, `transition/`, `closure/`, `labor/`, `materials/`, `evidence/`, `events/`, `notes/`, `checklist-status/`, plus `/api/v1/technician-profiles/`
* **Permissions (site-scoped):** `work_order.view`, `work_order.view_assigned`, `work_order.create`, `work_order.update`, `work_order.plan`, `work_order.assign`, `work_order.dispatch`, `work_order.start`, `work_order.hold`, `work_order.record`, `work_order.attach`, `work_order.complete`, `work_order.review`, `work_order.close`, `work_order.cancel`.

---

## 4. Verification

```bash
python -m pytest tests/test_workorders.py tests/test_workorder_state_machine_boundaries.py tests/test_workorder_reassignment.py tests/test_workorder_labor_enforcement.py tests/test_workorder_m08_boundary.py -v
```
Related docs: [M06_WORK_ORDER.md](../../../docs/modules/M06_WORK_ORDER.md), [DOMAIN_MODEL.md](../../../docs/DOMAIN_MODEL.md).
