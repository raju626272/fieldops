# FON-M07: Technician Workspace & Shifts (`apps.workspace`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Provides field technicians with a focused mobile-first job execution queue, quick drawer, travel/note/labor/parts/evidence capture, shift rosters, and digital sign-off while delegating authoritative WO state changes to M06.

---

## 1. Responsibilities & Core Architecture

* **My Jobs & Execution Drawer (`selectors.py`, `views.py`, `api_views.py`):** Filters assigned work orders cleanly (`my_jobs`) and computes daily capacity summaries (`daily_capacity_summary`) against `TechnicianProfile` & `Shift` schedules.
* **Authoritative Delegation (`services.py`):** Job actions (`start_job`, `pause_job`, `resume_job`, `complete_job`, `complete_job_with_signoff`, `consume_job_part`, `return_job_part`, `record_job_labor`, `record_job_material`, `upload_job_evidence`) orchestrate M06/M08/M09/M02 services without creating a duplicate work-order state machine (`D-041`).
* **Travel, Notes & Rosters (`models.py`):** Owns `TravelLog`, append-only `WorkNote`, workspace `Shift`, and `TechnicianProfile` availability/shift eligibility checks.

---

## 2. Models & Schema (`6` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `TravelLog` | `workspace_travellog` | En-route travel / arrival logs linked to `WorkOrder` & technician |
| `WorkNote` | `workspace_worknote` | Append-only technician field notes on a work order |
| `Shift` | `workspace_shift` | Technician roster shift schedules |
| `TechnicianProfile` | `workspace_technicianprofile` | Skills, shift assignment, and availability status per technician |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/workspace/`):** `models.py`, `services.py`, `selectors.py`, `serializers.py`, `forms.py`, `views.py`, `api_views.py`, `urls.py`, `api_urls.py`, `navigation.py`, `tests.py`.
* **Templates (`src/templates/workspace/`):** `my_jobs.html`, `job_detail.html`, `job_complete.html`, `my_profile.html`, `technicians_list.html`, `technician_detail.html`, `shifts_list.html`, `shift_form.html`, `_drawer.html`, `_jobs_list_partial.html`, `_notes_partial.html`.
* **Web UI Routes:** `/app/workspace/` (`/app/my-jobs/`, `/app/workspace/jobs/<id>/`, `start/`, `pause/`, `resume/`, `travel/`, `notes/`, `labor/`, `materials/`, `evidence/`, `parts/{consume,return}/`, `meters/reading/`, `defects/`, `complete/`, `/app/workspace/profile/`, `/app/shifts/`, `/app/technicians/`)
* **REST API Routes:** `/api/v1/workspace/jobs/` (`/{id}/`, `/{id}/{drawer,start,pause,resume,travel,notes,labor,materials,evidence,parts/consume,parts/return,meters/reading,defects,verify-asset,complete}/`), `/api/v1/workspace/capacity/`, `/api/v1/workspace/shifts/`, `/api/v1/workspace/technicians/`, `/api/v1/workspace/profile/availability/`
* **Access Model:** Enforces M06 assignment checks (`assert_can_execute`) and `work_order.*` / `inventory.consume` / `asset.meter.record` permissions.

---

## 4. Verification

```bash
python -m pytest src/apps/workspace/tests.py tests/test_workspace_execution.py tests/test_workspace_integration.py tests/test_workspace_completion.py tests/test_workspace_parts.py -v
```
Related docs: [M07_TECHNICIAN_WORKSPACE.md](../../../docs/modules/M07_TECHNICIAN_WORKSPACE.md), [END_TO_END_TECHNICIAN_WORKSPACE_EXECUTION_WORKFLOW.md](../../../docs/END_TO_END_TECHNICIAN_WORKSPACE_EXECUTION_WORKFLOW.md).
