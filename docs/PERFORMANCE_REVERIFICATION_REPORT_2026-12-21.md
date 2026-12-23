# FieldOps Nexus — Performance Defect Re-Verification Report

- **Date:** 2026-12-21
- **Branch / Commit:** `fix/performancereport` @ `7d8ee47` + uncommitted performance fixes (9 files)
- **Source Report:** `FieldOps_Nexus_Advanced_Performance_Testing_Report.xlsx` (Run date: 2026-12-18, Target: https://fieldops-9j45.onrender.com/, 68 FAIL rows)
- **Scope:** DEF-001 … DEF-011

## Verification Method

1. Full code audit of every affected view / form / serializer / service / config file.
2. **Executed DB tests** against a real PostgreSQL 17 instance — a throwaway trust-auth cluster was created in the local temp directory on port 5433 (local `fieldops` credentials are rejected by the installed Postgres service), used for the test runs, then stopped and deleted.
3. Regression suites for all touched areas (login throttle, checklists, dashboards, workorders).
4. The one workorders-suite failure was isolated by stashing all changes and re-running on clean HEAD (see "Pre-existing failure" below).
5. `py_compile` on all edited files and `manage.py check` (Django system check).

> Note: SQLite cannot be used for these tests — `src/config/settings/base.py` explicitly requires a PostgreSQL URL ("PostgreSQL is mandatory").

## Test Execution Results

| Suite | Result |
|---|---|
| `tests/test_advanced_performance_report_fixes.py` (9 tests) | PASS **9 passed** |
| `test_security_audit_remediation` (web-login throttle) + `tests/checklists/` | PASS **61 passed** |
| Dashboard-filtered tests (`-k "my_work or dashboard"`) | PASS **145 passed** |
| `tests/test_workorders.py` | WARN 51 passed, **1 pre-existing failure** |
| `py_compile` + Django system check | PASS No issues |

### Bug caught during verification

The first bulk-write version of `save_responses` routed new answers to `bulk_update`. Because `InspectionResponse` uses a UUID primary key with a default, unsaved instances already carry a `pk`, so a `pk is None` check never fired and updates silently affected zero rows. The new regression test caught this; it is fixed by deciding create-vs-update via membership in the existing-rows dict (`src/apps/checklists/services.py:532-549`), and the test now passes.

### Pre-existing failure (not caused by these fixes)

`tests/test_workorders.py::test_status_cards_only_filter_scoped_work_order_list` fails identically on clean HEAD with all changes stashed. It asserts `<div class="wo-status-card` markup in the work-order list HTML — a template/CSS issue unrelated to performance changes. It should be fixed separately.

## Defect-by-Defect Status

| Defect | Severity | Status | Evidence |
|---|---|---|---|
| DEF-001 — 502s at 10–15 VUs | High / P1 | PARTIAL Mitigated | Threads 6->10 (`render.yaml:36`). Root cause (Free tier, 1 worker, 512 MB, web+Celery in one container) remains — full closure needs a non-Free plan. Live retest required. |
| DEF-002 — capacity knee ~5 VUs | High / P1 | PARTIAL Mitigated | Query consolidation (DEF-003/004/005/011) + thread bump. Live 5–15 VU retest required. |
| DEF-003 — `/app/work-orders/mine/` 32–60 s | High / P1 | PASS Fixed, test passed | `Paginator(qs, 25)`, `annotate(evidence_count_val=Count(...))`, batched `get_checklist_summaries()`, per-site memo (`src/apps/workorders/ui_views.py:223-240`). ≤15 queries, zero writes on GET asserted. |
| DEF-004 — slow operational pages | Medium / P2 | PASS Fixed, test passed | Checklists annotate + single aggregate, incident-dashboard short-circuit, portal form write removal (PR #67) + **my-work single filtered aggregate** (`src/apps/dashboards/metrics.py:1033`); my-work metrics ≤4 queries asserted. |
| DEF-005 — write-step latency | Medium / P2 | PASS Fixed in targeted paths, test passed | Bulk checklist answers: 1 INSERT / 1 UPDATE (`src/apps/checklists/services.py:549-551`); bulk evidence links on convert (`src/apps/incidents/services.py:583`); single-query assignment validation (`src/apps/workorders/assignment_rules.py:192`). Start/complete were already lean single-transition paths. |
| DEF-006 — concurrent assign HTTP 400 | Medium / P2 | PASS Fixed, test passed | `eligible_technicians` vs `available_technicians` split; bound POSTs validate against eligible set (`src/apps/workorders/forms.py:498`). |
| DEF-007 — trivial responses slow @20–30 parallel | Medium / P2 | PARTIAL Mitigated | Threads 6->10 (`render.yaml:36`) reduces queueing for I/O-bound requests. Full closure needs more workers/CPU. |
| DEF-008 — unbounded SR description | Low / P3 | PASS Fixed, test passed | 5,000-char cap at service, API serializers, staff form, portal forms (`src/apps/incidents/services.py:71`). |
| DEF-009 — shared-IP login throttle | Low / P3 | PASS Fixed (web + API), tests passed | Web: known accounts bucketed per IP+account (`src/apps/accounts/views.py:73`), cleared on success (`:88`); unknown identifiers keep the pure-IP spray bucket, so the previous security behaviour/test still passes. API: per IP+login-id (`src/apps/accounts/api.py:56-57`). |
| DEF-010 — login 0.9–3.95 s vs 1 s target | Low / P3 | FAIL Not fixed (by design) | OWASP Argon2id unchanged (`src/apps/accounts/hashers.py:40-41`, `time_cost=2`, `memory_cost=19456`, semaphore = 2). Hitting ≤1 s on Render Free would require weakening password hashing (not acceptable) or more CPU. |
| DEF-011 — reservations conn error / spike | Medium / P2 | PASS Fixed in code, test passed | 4 counts -> 1 aggregate + materialised warehouses (`src/apps/inventory/views.py:439-444`). Transient spike needs live re-sampling. |

## Score Summary

- **Fixed in code with passing DB tests (7):** DEF-003, DEF-004, DEF-005, DEF-006, DEF-008, DEF-009, DEF-011
- **Mitigated, infrastructure-bound (3):** DEF-001, DEF-002, DEF-007
- **Not fixed, by security design (1):** DEF-010

### What "mitigated" means

Mitigated = severity reduced, root cause still present. Example: DEF-007 trivial requests queue behind the 6-thread ceiling; raising threads to 10 shortens the queue, but the single Free-tier worker (512 MB, shared with Celery) is still the bottleneck at 20–30 parallel VUs. The defect is improved, not closed.

### Why DEF-010 is not fixed

Login POST measured 0.9–3.95 s against a provisional ≤1 s target. Login cost is dominated by OWASP 2023 Argon2id verification (19 MiB, 2 iterations), which is intentionally expensive to resist GPU/ASIC cracking, behind a concurrency semaphore (`ARGON2_MAX_CONCURRENT=2`) that protects the 512 MB container. On Render Free's shared vCPU this cannot meet ≤1 s without weakening password security. Closure options: (1) accept a realistic Free-tier login SLA (e.g. P95 ≤ 2.5–3.0 s), or (2) upgrade CPU so hashing completes faster at full strength.

## Changed Files

| File | Change |
|---|---|
| `src/apps/accounts/views.py` | DEF-009 web-login throttle partition (IP+account for known users, IP spray bucket for unknown identifiers, clear on success) |
| `src/apps/dashboards/metrics.py` | DEF-004 my-work KPI counts -> single filtered aggregate |
| `src/apps/checklists/services.py` | DEF-005 `save_responses` bulk_create/bulk_update |
| `src/apps/incidents/services.py` | DEF-005 bulk evidence linking on convert (`ignore_conflicts`) |
| `src/apps/workorders/assignment_rules.py` | DEF-005 overlap + active-jobs -> single aggregate |
| `render.yaml` | DEF-001/002/007 mitigation: `GUNICORN_THREADS` 6->10, explicit `WEB_CONCURRENCY=1` |
| `docs/DEPLOYMENT.md`, `docs/OPERATIONS_ADMIN_GUIDE.md` | Thread-value sync (6->10) |
| `tests/test_advanced_performance_report_fixes.py` | +3 regression tests (web DEF-009, my-work DEF-004, bulk DEF-005) |

## Remaining Actions

1. Commit and push the changes (currently an uncommitted working tree on `fix/performancereport`).
2. Deploy to Render and re-benchmark live:
   - 5 / 10 / 15 VU ladder + login bursts (DEF-001, DEF-002)
   - 20–30 parallel trivial requests (DEF-007)
   - Full lifecycle timing end-to-end (DEF-005)
   - Login P95 (DEF-010)
   - 10–30 samples of `/app/inventory/reservations/` (DEF-011)
3. Decide on hosting/SLA: upgrade Render plan (fully closes DEF-001/002/007) or formally revise provisional thresholds for Free tier (DEF-010).
4. Fix the pre-existing `test_status_cards_only_filter_scoped_work_order_list` template-assertion failure separately.
