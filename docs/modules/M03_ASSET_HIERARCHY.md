# M03 Asset Hierarchy

Part of FieldOps Nexus (`src/apps/assets/`).

- **Purpose:** Track physical/logical parent-child relationships between machines, assemblies, components, and replaceable parts.
- **Owns:** `AssetComponent` edges (`ASSEMBLY`, `COMPONENT`, `REPLACEABLE_PART`), tree traversal, cycle/depth/site/tenant checks, and hierarchy audit events.
- **Depends on:** M02 (`Asset` registry), M01 (`Site` boundaries).
- **Used by:** M04 (maintenance), M05 (incidents), M06 (work orders) via `{% hierarchy_trail %}` breadcrumbs, and M09 (inventory) via `part_number` catalog search links (`/app/inventory/parts/?q=<part_number>`).
- **Boundary rules:** No duplicate asset records. Parent and child must share the same organization and site. Self-parenting and cycles (`A -> B -> C -> A`) are rejected. Hierarchy changes are written to `AuditLog`.

## Implementation (`src/apps/assets/`)

- **`models.py` (`AssetComponent`):** Directed parent -> child link (`child` is `OneToOneField`, so each node has at most one parent), with `relationship_type`, `quantity` (`1..10000`), `part_number`, and `notes`.
- **`hierarchy.py`:**
  - `_lock_org()`: Per-organization PostgreSQL transaction lock (`pg_advisory_xact_lock(org.pk.int & 0x7FFFFFFFFFFFFFFF)`) with `SET LOCAL lock_timeout = '3s'`. Raises `hierarchy_lock_timeout` on contention.
  - `add_component()`, `move_component()`, `replace_component()`, `remove_component()`: Atomic operations with audit logging.
  - `ancestors()` / `subtree_height()`: Bounded traversal guarding against cycles and runaway depth.
  - `check_link()`: Enforces all structural rules using the actual error codes below.
- **`views.py`:** `HierarchyHubView` (`/app/assets/hierarchy/`), `ComponentListView` (`/app/assets/components/`), `AssetTreeView` (`/app/assets/<pk>/tree/`), `AssetQuickViewModal` (`/app/assets/<pk>/quick-view/`), plus add/move/replace/edit/remove POST views that display validation errors as flash messages.
- **Breadcrumbs & M09 bridge:** `{% hierarchy_trail %}` in `src/apps/ui/templatetags/ui_tags.py` renders upstream links on work order and incident detail pages (escaped with `format_html`). Tree nodes, detail cards, quick-view modals, and the component list link `part_number` to `/app/inventory/parts/?q=<part_number>` using `|urlencode`.

## Validation Rules (`check_link` in `hierarchy.py`)

1. No self-parenting (`self_parent`).
2. Same organization (`cross_tenant`).
3. Same site (`site_mismatch`).
4. Parent and child cannot be `RETIRED` or `DISPOSED` (`asset_terminal`).
5. No direct or multi-hop cycles (`hierarchy_cycle`).
6. Child cannot already have a parent when adding (`already_has_parent`); use move instead.
7. Maximum nesting depth `MAX_DEPTH = 8` (`hierarchy_too_deep`).
8. Whole-number quantity from `1` to `10000` (`invalid_quantity`).
9. Type checks prevent invalid nesting (`child_cannot_be_parent`, `parent_cannot_be_child`).

## Tests

The original standalone M03 verification scripts (`verify_phase1_error_handling.py`, `verify_hierarchy_phases.py`, `verify_phase2_breadcrumbs.py`, `verify_phase3_parts_bridge.py`, `verify_hierarchy_ui.py`) were removed in PR #83 (`f08bd36`). Active automated tests live in:

- `tests/test_hierarchy_phases.py`
- `tests/test_hierarchy_ui.py`
- `tests/test_assets.py`
- `src/apps/assets/tests.py`

Run them with:
```powershell
python -m pytest tests/test_hierarchy_phases.py tests/test_hierarchy_ui.py tests/test_assets.py src/apps/assets/tests.py -q
```
