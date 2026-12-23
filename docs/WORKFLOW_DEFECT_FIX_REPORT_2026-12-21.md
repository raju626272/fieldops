# FieldOps Nexus — Workflow Defect Fix & Verification Report

- **Date:** 2026-12-21
- **Branch / Commit:** `fix/performancereport` @ `7d8ee47` + uncommitted workflow & performance fixes
- **Source Report:** `FieldOps_Nexus_90_Days_Workflow_Verification.xlsx` (Retest 21 Dec: `DEF-002` and `DEF-009` already marked `FIXED`; **11 open defects** `DEF-001`, `DEF-003`–`DEF-008`, `DEF-010`–`DEF-013` + 1 blocked item `BLK-001`)
- **Scope:** Workflow 1 through Workflow 7 open bugs (`DEF-001`, `DEF-003`, `DEF-004`, `DEF-005`, `DEF-006`, `DEF-007`, `DEF-008`, `DEF-010`, `DEF-011`, `DEF-012`, `DEF-013`)

## Verification Method

1. Root-cause code inspection across forms, views, REST API serializers, service layers, and Django templates for all 11 open workflow defects.
2. Implemented targeted fixes while preserving all pre-existing uncommitted performance and auth changes already in the working tree.
3. Added end-to-end regression tests covering all 11 defects in `tests/test_workflow_verification_defects.py` and updated `tests/test_asset_workflow_validations.py` to match the alphanumeric rule for asset names and reasons (`DEF-008`).
4. Executed `ruff check` across all 21 modified and newly created Python files (`All checks passed!`).
5. Executed the 16 affected `pytest` suites against a live local PostgreSQL instance (via `run_with_pg.py`) after all final edits.

## Test Execution Results

| Suite / Command | Result |
|---|---|
| `ruff check` (all 21 modified / added Python files) | PASS **All checks passed!** |
| Affected `pytest` run (`tests/test_workflow_verification_defects.py`, `tests/test_asset_workflow_validations.py`, `tests/test_bug_001_technician_assignment.py`, `tests/test_advanced_performance_report_fixes.py`, `tests/test_identification.py`, `tests/test_workspace_scan.py`, `tests/test_site_form_validation.py`, `tests/test_m04_ui.py`, `tests/test_m04_maintenance.py`, `tests/test_m04_api.py`, `tests/test_incidents.py`, `tests/test_incident_comments.py`, `tests/test_ui_actions.py`, `tests/test_excel_defects_regression.py`, `tests/test_part_and_portal_form_validations.py`, `src/apps/sla/tests.py`) | PASS **280 passed**, 1 pre-existing warning (`CacheKeyWarning` in `test_def005_def006_auth_long_email_400_and_login_throttle_429`) in **69.54s** |

## Defect-by-Defect Status

| Defect | Workflow / Area | Severity | Workbook Status (21 Dec) | Fix Status | Root Cause & Verification Evidence |
|---|---|---|---|---|---|
| **DEF-001** | WF 3 — Work Order Execution (`TC-FN-WF03-02-P`, `TC-RT-001-N`) | High | FAIL | PASS **Fixed, test passed** | `AssignForm` (inherited by `ReassignForm`) and `ScheduleAssignmentView` used `available_technicians()`, hiding active, site-authorized technicians with overlapping slot bookings from the GET picker. Switched picker choices to `eligible_technicians()` in `src/apps/workorders/forms.py` and `src/apps/workorders/ui_views.py` while keeping inactive/on-leave/off-duty exclusions (`DEF-002`) and explicit domain overlap checks intact. Verified in `test_def001_booked_eligible_technician_remains_selectable_in_assign_and_reassign_ui`. |
| **DEF-002** | WF 3 — Work Order Execution (`TC-FN-WF03-08-N`, `TC-RT-002-N`) | Medium | FIXED (prior pass) | PASS **Preserved, verified** | Inactive/undispatchable technicians remain excluded by `eligible_technicians()` and verified in `tests/test_bug_001_technician_assignment.py`. |
| **DEF-003** | WF 6 — QR / Barcode Asset Context (`TC-FN-WF06-06-N`, `TC-FN-WF06-09-N`, `TC-RT-003-N`) | High | FAIL | PASS **Fixed, test passed** | `ScanView.post` passed raw manual entries containing `/` or full URLs directly to `reverse()`, raising `NoReverseMatch` (HTTP 500). Updated `ScanView.post` (`src/apps/identification/views.py`) to extract tokens via `services.extract_token()` and return a friendly `404` (`identification/not_found.html`) for empty/slash/traversal inputs or `NoReverseMatch`; added the same guard to `PortalScanView.post` (`src/apps/portal/views.py`). Verified in `test_def003_scan_view_parses_full_url_and_rejects_path_junk_without_500`. |
| **DEF-004** | WF 7 — Audit Evidence (`TC-RT-004-N`) | Medium | FAIL | PASS **Fixed, test passed** | Audit list and detail templates rendered `occurred_at` in the active local timezone under a `Timestamp (UTC)` label. Wrapped `occurred_at` rendering in `{% timezone "UTC" %}...{% endtimezone %}` in `src/templates/audit/list.html` and `src/templates/audit/detail.html`. Verified under `Asia/Kolkata` (`+05:30`) in `test_def004_audit_trail_renders_utc_under_utc_header_even_when_local_tz_active`. |
| **DEF-005** | WF 7 — Client Portal (`TC-FN-WF07-07-N`, `TC-RT-005-N`) | Medium | SKIPPED on retest | PASS **Fixed, test passed** | Portal `request_detail.html` showed `"Action Required: Confirm Service Completion ... and supervisor review has been approved"` whenever `eligible_for_reopen` was true (including before supervisor approval, when `eligible_for_confirmation` is false). Separated the two states in `src/templates/portal/request_detail.html` so `"Pending Supervisor Review"` displays until `eligible_for_confirmation` becomes true. Verified in `test_def005_portal_resolved_request_before_supervisor_review_hides_premature_confirm_copy`. |
| **DEF-006** | WF 2 — PM Scheduler (`TC-FN-WF02-07-N`, `TC-RT-006-N`) | Low | FAIL | PASS **Fixed, test passed** | `ScheduleForm` silently accepted past `start_date` values (e.g. `2020-01-01`). Updated `ScheduleForm.clean()` (`src/apps/maintenance/forms.py`) and `ScheduleCreateView` (`src/apps/maintenance/views.py`) to reject `start_date < today` (site date) with `"Start date cannot be in the past."` when creating a new schedule. Verified in `test_def006_pm_schedule_form_rejects_past_start_date`. |
| **DEF-007** | WF 6 — Incident Creation (`TC-RT-007-N`) | Low | FAIL | PASS **Fixed, test passed** | `DOMContentLoaded` in `src/templates/incidents/create.html` ran `runCheck()` unconditionally on POST error re-render and when `title` was empty, showing the duplicate banner alongside empty-title errors. Updated `runCheck()` to require non-empty `title` and skip initial execution when validation error elements are rendered. Verified in `test_def007_and_def012_empty_title_and_different_fault_on_same_asset`. |
| **DEF-008** | WF 1 — Asset Master & Actions (`TC-RT-008-N`) | Low | FAIL | PASS **Fixed, test passed** | Switched `AssetForm.name` / `clean_name` (`validate_title`), `AssetForm.clean_reason`, `AssetStatusView`, and `DocumentRemoveView` (`validate_work_text`) in `src/apps/assets/forms.py` and `src/apps/assets/views.py` to accept alphanumeric names/reasons (`"Retest Pump 42"`, `"Outdated 2024"`) while still rejecting pure-digit values (`"546556"`) and HTML tags. Updated `tests/test_asset_workflow_validations.py` and verified in `test_def008_alphanumeric_asset_name_and_reasons_allowed_while_pure_digits_blocked`. |
| **DEF-009** | WF 4 — Portal Priority (`TC-RT-009-N`) | Low | FIXED (prior pass) | PASS **Retained** | Already marked `FIXED` in workbook; validated via `tests/test_part_and_portal_form_validations.py`. |
| **DEF-010** | WF 1 — Site Management (`TC-FN-WF01-16-N`, `TC-RT-010-N`) | Medium | FAIL | PASS **Fixed, test passed** | Added `ISO_3166_ALPHA2_CODES` validation in `SiteForm` (`src/apps/sites/forms.py`, also stopping unknown bound POST values from entering `choices`) and `SiteCreateSerializer.validate_country` (`src/apps/sites/api_views.py`) so placeholder codes like `"ZZ"` are rejected while valid ISO codes like `"IN"`, `"US"`, and `"IE"` remain accepted. Verified in `test_def010_site_rejects_invalid_iso_country_code_zz` and `tests/test_site_form_validation.py`. |
| **DEF-011** | WF 2 / 5 / 7 — Free-text HTML Rejection (`TC-FN-WF02-10-N`, `TC-FN-WF05-09-N`, `TC-FN-WF07-09-N`, `TC-RT-011a-N`, `TC-RT-011b-N`) | Low | FAIL | PASS **Fixed, test passed** | Added `_HTML_TAG_RE` rejection to PM plan `name` / `description` (`src/apps/maintenance/forms.py`, `src/apps/maintenance/api_views.py`), stock receipt `reference` / `reason` (`src/apps/inventory/forms.py`, `src/apps/inventory/api_views.py`), SR transition `reason` (`src/apps/incidents/views.py`, `src/apps/incidents/api_views.py`), and comment inputs (`ServiceRequestCommentForm`, `RequestCommentCreateView`, `PortalCommentCreateView`, `ServiceRequestCommentWriteSerializer`). Verified in `test_def011_html_tags_rejected_consistently_across_pm_inventory_reject_and_portal_comment` and `tests/test_incident_comments.py`. |
| **DEF-012** | WF 6 — Duplicate Incident Matching (`TC-FN-WF06-12-N`, `TC-RT-012-N`) | Low | FAIL | PASS **Fixed, test passed** | Updated `find_duplicate_incidents` in `src/apps/incidents/services.py` so when both candidate and existing open reports provide a `title` and `description`, both must match (`title_match and desc_match`), allowing a distinct fault title (e.g., `"hydraulic leak"`) even when brief notes share phrasing while preserving description-only API duplicate checks. Verified in `test_def007_and_def012_empty_title_and_different_fault_on_same_asset` and `tests/test_incidents.py`. |
| **DEF-013** | WF 4 — SLA Priority Uniqueness (`TC-FN-WF04-10-N`, `TC-RT-013-N`) | Low | FAIL | PASS **Fixed, test passed** | Updated `_ensure_scope_available`, `create_profile`, `update_profile`, `set_profile_active`, and `set_target` (`src/apps/sla/services.py`) plus `ProfileCreateView.post` (`src/apps/sla/views.py`) so active profiles on the same scope are permitted when configured with disjoint `SLATarget` priorities (e.g. `HIGH` and `CRITICAL`), while overlapping priorities and targetless scope conflicts remain rejected. Verified in `test_def013_sla_allows_separate_high_and_critical_profiles_for_same_site` and `src/apps/sla/tests.py`. |
| **BLK-001** | WF 2 — Scheduler Cron Live Tick (`TC-FN-WF02-04-P`) | Low | BLOCKED (time-gated) | ⏳ **Environment-dependent** | Time-gated observation waiting for live Render cron tick (`~00:06` / `~05:36` IST); scheduler generation logic covered by `tests/test_m04_maintenance.py` and `tests/test_m04_ui.py`. |

## Modified & Added Files (Workflow Fixes)

| File | Purpose |
|---|---|
| `src/apps/workorders/forms.py` | DEF-001: Use `eligible_technicians()` in `AssignForm` / `ReassignForm` picker choices |
| `src/apps/workorders/ui_views.py` | DEF-001: Use `eligible_technicians()` for schedule assignment lists |
| `src/apps/identification/views.py` | DEF-003: Normalize manual scan URLs via `extract_token()` and return 404 instead of 500 |
| `src/apps/portal/views.py` | DEF-003, DEF-011: Safe scan `NoReverseMatch` 404 handling; reject HTML in portal comments |
| `src/templates/audit/list.html` | DEF-004: Render audit timestamps in explicit UTC under `Timestamp (UTC)` |
| `src/templates/audit/detail.html` | DEF-004: Render detail timestamp in explicit UTC (`Timestamp (UTC)`) |
| `src/templates/portal/request_detail.html` | DEF-005: Guard confirmation approval copy strictly on `eligible_for_confirmation` |
| `src/apps/sites/forms.py` | DEF-010: Enforce `ISO_3166_ALPHA2_CODES` on country choices and validation |
| `src/apps/sites/api_views.py` | DEF-010: Enforce `ISO_3166_ALPHA2_CODES` in `SiteCreateSerializer.validate_country` |
| `src/apps/maintenance/forms.py` | DEF-006, DEF-011: Reject past `start_date` on new schedules; reject HTML in `PlanForm` |
| `src/apps/maintenance/views.py` | DEF-006: Pass `site=plan.site` to `ScheduleForm` for site-local date checks |
| `src/apps/maintenance/api_views.py` | DEF-011: Reject HTML tags in `PlanWriteSerializer` (`name`, `description`) |
| `src/templates/incidents/create.html` | DEF-007: Require non-empty `title` and skip initial duplicate check when errors exist |
| `src/apps/incidents/services.py` | DEF-012: Require both title and description match when both are provided |
| `src/apps/incidents/forms.py` | DEF-011: Reject HTML tags in `ServiceRequestCommentForm.clean_body` |
| `src/apps/incidents/views.py` | DEF-011: Reject HTML tags in transition reason and UI comment creation |
| `src/apps/incidents/api_views.py` | DEF-011: Reject HTML tags in `ServiceRequestCommentWriteSerializer` and `RequestTransitionSerializer` |
| `src/apps/inventory/forms.py` | DEF-011: Reject HTML tags in `ReceiveForm` (`reference`, `reason`) |
| `src/apps/inventory/api_views.py` | DEF-011: Reject HTML tags in `StockInSerializer` (`reference`, `reason`) |
| `src/apps/assets/forms.py` | DEF-008: Allow alphanumeric asset names/reasons while blocking pure digits and HTML |
| `src/apps/assets/views.py` | DEF-008: Allow alphanumeric asset status/document reasons while blocking pure digits |
| `src/apps/sla/services.py` | DEF-013: Priority-aware overlap check in `_ensure_scope_available` and profile/target writes |
| `src/apps/sla/views.py` | DEF-013: Forward configured `target_priorities` during SLA profile creation |
| `tests/test_asset_workflow_validations.py` | DEF-008: Updated assertions for alphanumeric asset name/reason behavior |
| `tests/test_workflow_verification_defects.py` | Regression tests covering all 11 open workflow verification defects |

## Score Summary

- **Fixed in code with passing PostgreSQL tests:** **11** (`DEF-001`, `DEF-003`, `DEF-004`, `DEF-005`, `DEF-006`, `DEF-007`, `DEF-008`, `DEF-010`, `DEF-011`, `DEF-012`, `DEF-013`)
- **Previously marked fixed in workbook:** **2** (`DEF-002`, `DEF-009`)
- **Environment time-gated observation (unchanged):** **1** (`BLK-001` — live Render scheduler cron tick)

## Remaining Actions

1. Commit and deploy the changes from `fix/performancereport` to Render.
2. Re-run the failed/skipped test cases from `FieldOps_Nexus_90_Days_Workflow_Verification.xlsx` against the live deployment (`TC-RT-001-N`, `TC-RT-003-N`..`TC-RT-008-N`, `TC-RT-010-N`..`TC-RT-013-N`) and confirm `BLK-001` (`TC-FN-WF02-04-P`) after a scheduled cron tick (`~00:06` / `~05:36` IST).
