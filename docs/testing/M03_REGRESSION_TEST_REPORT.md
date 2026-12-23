# Regression Test Report: Module M03 (Asset Hierarchy)

**Project:** FieldOps Nexus
**Module:** M03 Asset Hierarchy (`src/apps/assets/`)
**Run Date:** 2026-10-09 (historical report; standalone scripts below were removed in PR #83, `f08bd36`)
**Current Equivalent Pytest Suites:** `tests/test_hierarchy_phases.py`, `tests/test_hierarchy_ui.py`, `tests/test_assets.py`, `src/apps/assets/tests.py`
**Result:** PASS (31/31)

## 1. Summary

Regression checks covering M03 structural rules, transaction locking, upstream breadcrumb links, M09 parts catalog links, and tree UI components.

| Suite | Historical Script (removed in PR #83) | Tests | Passed | Failed | Status |
| :--- | :--- | :---: | :---: | :---: | :---: |
| Domain Integrity & Guardrails | `scripts/verify_phase1_error_handling.py` | 10 | 10 | 0 | PASS |
| Component Move & Re-Parenting | `scripts/verify_hierarchy_phases.py` | 5 | 5 | 0 | PASS |
| Upstream Lineage & Breadcrumbs | `scripts/verify_phase2_breadcrumbs.py` | 4 | 4 | 0 | PASS |
| M09 Parts Catalog Bridge | `scripts/verify_phase3_parts_bridge.py` | 7 | 7 | 0 | PASS |
| UI Tree Renderer & Hub KPIs | `scripts/verify_hierarchy_ui.py` | 5 | 5 | 0 | PASS |
| **TOTAL** | | **31** | **31** | **0** | **PASS** |

## 2. Suite Results

### Domain Integrity & Guardrails
Target: `src/apps/assets/hierarchy.py`, `src/apps/assets/views.py`

| ID | Scenario | Expected | Actual | Status |
| :--- | :--- | :--- | :--- | :---: |
| REG-M03-01 | Self-parenting (`A -> A`) | Reject with `self_parent` | Blocked (`self_parent`) | PASS |
| REG-M03-02 | Cross-tenant link | Reject with `cross_tenant` | Blocked (`cross_tenant`) | PASS |
| REG-M03-03 | Cross-site link | Reject with `site_mismatch` | Blocked (`site_mismatch`) | PASS |
| REG-M03-04 | Terminal parent (`RETIRED`/`DISPOSED`) | Reject with `asset_terminal` | Blocked (`asset_terminal`) | PASS |
| REG-M03-05 | Direct cycle (`A -> B -> A`) | Reject with `hierarchy_cycle` | Blocked (`hierarchy_cycle`) | PASS |
| REG-M03-06 | Multi-hop cycle (`A -> B -> C -> A`) | Reject with `hierarchy_cycle` | Blocked (`hierarchy_cycle`) | PASS |
| REG-M03-07 | Child already has parent | Reject with `already_has_parent` | Blocked (`already_has_parent`) | PASS |
| REG-M03-08 | Max depth exceeded (`MAX_DEPTH = 8`) | Reject with `hierarchy_too_deep` | Blocked (`hierarchy_too_deep`) | PASS |
| REG-M03-09 | Quantity bounds (`1 <= Q <= 10000`) | Reject with `invalid_quantity` | Blocked (`invalid_quantity`) | PASS |
| REG-M03-10 | UI error flash banners | Render error message on POST | Flash banner rendered | PASS |

### Component Move, Re-Parenting & Locking
- Re-parenting updates the parent edge atomically without leaving orphan records.
- Per-org PostgreSQL advisory locking (`pg_advisory_xact_lock(org.pk.int & 0x7FFFFFFFFFFFFFFF)` with `lock_timeout = '3s'`) serializes concurrent hierarchy edits.
- Audit log records parent before/after state and acting user.

### Upstream Lineage & Breadcrumbs
- `{% hierarchy_trail %}` renders `ROOT-MACHINE > SUB-ASSEMBLY > COMPONENT` links to `/app/assets/<id>/?tab=hierarchy`.
- Shown on M06 work order and M05 incident detail pages for nested components; empty for standalone/root assets.
- Uses `format_html` / `format_html_join` for HTML escaping (no schema changes required in `workorders` or `incidents`).

### M09 Parts Catalog Bridge
- Tree node cards, asset detail parent cards, quick-view modal, and `/app/assets/components/` link part numbers to `/app/inventory/parts/?q=<part_number>`.
- Special characters (e.g. `VALVE/HYD-100` -> `VALVE%2FHYD-100`) are encoded with `|urlencode`.

### Presentation Layer
- Inline SVG icons, hub KPIs (Root Assemblies, Sub-Items, Replaceable Parts, Missing Part Numbers), client-side search/filter pills, expand/collapse controls, and Move/Replace/Quick Inspect actions verified.

## 3. Notes
- Critical/High defects in run: `0`.
- Re-run active pytest equivalents with `python -m pytest tests/test_hierarchy_phases.py tests/test_hierarchy_ui.py tests/test_assets.py src/apps/assets/tests.py -q`.
