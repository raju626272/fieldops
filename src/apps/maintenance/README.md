# FON-M04: Preventive Maintenance (`apps.maintenance`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns time- and meter-based maintenance plans, drift-free calendar recurrence, missed-cycle collapse, concurrency-safe work-order demand generation, and PM compliance analytics.

---

## 1. Responsibilities & Core Architecture

* **Time & Meter Schedules (`models.py`, `recurrence.py`):** `MaintenancePlan` holds active plans for an asset/site (optional M08 `checklist_key`). `MaintenanceSchedule` tracks `TIME` (`DAILY`/`WEEKLY`/`MONTHLY`/`QUARTERLY`/`YEARLY`) with calendar clamping (no date drift) or `METER` thresholds against M02 `AssetMeter`.
* **Single-WO-Per-Cycle Guarantee (`services.py`):** Uses row locks on the schedule plus DB constraint `UNIQUE (schedule, sequence)` and partial unique index on `WorkOrder.source_id` so scheduled Celery runs or retries never generate duplicate work orders. All work orders are created exclusively through `workorders.services.create_work_order`.
* **Missed-Cycle Collapse (`D-045`):** Overdue backlogs collapse into a single catch-up work order recording skipped occurrences in `MaintenanceCycle.skipped`.
* **Active-Tenant Celery Fan-Out (`tasks.py`):** Beat calls `fan_out_maintenance` every 15 minutes (`CELERY_MAINTENANCE_FANOUT_SECONDS`), dispatching `generate_due_maintenance_for_org` only for active organizations holding active plans/schedules.

---

## 2. Models & Schema (`9` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `MaintenancePlan` | `maintenance_maintenanceplan` | Asset-bound PM policy (`priority`, `estimated_hours`, `checklist_key`) |
| `MaintenanceSchedule` | `maintenance_maintenanceschedule` | Time or meter trigger configuration, maintenance window, `next_sequence`, `next_due_*` |
| `MaintenanceCycle` | `maintenance_maintenancecycle` | Immutable record of each generated occurrence linked 1:1 to a `WorkOrder` |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/maintenance/`):** `models.py`, `recurrence.py`, `services.py`, `selectors.py`, `forms.py`, `views.py`, `api_views.py`, `urls.py`, `permissions.py`, `navigation.py`, `tasks.py`.
* **Templates (`src/templates/maintenance/`):** `plans.html`, `plan_detail.html`, `plan_form.html`, `schedule_detail.html`, `schedule_form.html`, `due.html`, `history.html`, `_cycle_table.html`.
* **Web UI Routes:** `/app/maintenance/plans/` (`new/`, `<id>/`, `<id>/edit/`, `<id>/active/`, `<id>/schedules/new/`), `/app/maintenance/schedules/<id>/` (`edit/`, `<action>/`), `/app/maintenance/due/`, `/app/maintenance/history/`
* **REST API Routes:** `/api/v1/maintenance-plans/` (`/{id}/enable/`, `/{id}/disable/`, `/{id}/schedules/`, `generate-work-orders/`, `/{id}/generate-work-orders/`), `/api/v1/maintenance-schedules/` (`/{id}/enable/`, `/{id}/disable/`, `/{id}/generate/`, `/{id}/cycles/`), `/api/v1/maintenance-cycles/` (`compliance/`)
* **Celery Tasks:** `apps.maintenance.tasks.fan_out_maintenance`, `apps.maintenance.tasks.generate_due_maintenance_for_org`, `apps.maintenance.tasks.generate_due_maintenance`, `apps.maintenance.tasks.generate_schedule`
* **Permissions (site-scoped):** `maintenance.view`, `maintenance.create`, `maintenance.update`, `maintenance.generate`.

---

## 4. Verification

```bash
python -m pytest tests/test_m04_api.py tests/test_m04_maintenance.py tests/test_m04_recurrence.py tests/test_m04_recurrence_edit.py tests/test_m04_concurrency.py tests/test_m04_ui.py -v
```
Related docs: [M04_PREVENTIVE_MAINTENANCE.md](../../../docs/modules/M04_PREVENTIVE_MAINTENANCE.md), [DOMAIN_MODEL.md](../../../docs/DOMAIN_MODEL.md).
