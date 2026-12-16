# FON-M02 / M03: Asset Registry, Hierarchy & Meters (`apps.assets`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns physical equipment records, custom category attributes, parent-child assembly trees, usage meters/readings, health metrics, documents, and immutable location/status history.

---

## 1. Responsibilities & Core Architecture

* **Asset Lifecycle (`workflow.py`, `services.py`):** Validated transitions `ACTIVE` $\leftrightarrow$ `UNDER_MAINTENANCE` $\rightarrow$ `OUT_OF_SERVICE` $\rightarrow$ `RETIRED` / `DISPOSED`. Automatic work-order coupling via `on_work_order_started` and `on_work_order_closed` moves active assets under maintenance and restores them only when no concurrent live work orders remain (`D-058`).
* **Custom Category Attributes (`attributes.py`):** Per-organization `AssetCategory.attribute_definitions` (`text`, `number`, `date`, `choice`) validated server-side into `Asset.attributes`.
* **Equipment Hierarchy (`hierarchy.py`, `health.py`):** `AssetComponent` forest (`ASSEMBLY`, `COMPONENT`, `REPLACEABLE_PART`) with cycle protection, max depth 8, same-org/same-site enforcement, advisory locking, and batched subtree health rollups.
* **Meters & History:** Monotonic `AssetMeterReading` counters driving meter-based PM schedules (M04), `AssetDocument` attachments via `apps.files`, and append-only `AssetStatusHistory` / `AssetLocationHistory`.

---

## 2. Models & Schema (`4` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `AssetCategory` | `assets_assetcategory` | Org category definitions and JSON attribute schemas |
| `Asset` | `assets_asset` | Master equipment record (`asset_tag`, site, zone, status, custom attributes) |
| `AssetStatusHistory` | `assets_assetstatushistory` | Append-only operational status transitions |
| `AssetLocationHistory` | `assets_assetlocationhistory` | Append-only site/zone relocation trail |
| `AssetDocument` | `assets_assetdocument` | Linked documents backed by `files.Attachment` |
| `AssetMeter` | `assets_assetmeter` | Hours, cycles, or odometer meter definitions per asset |
| `AssetMeterReading` | `assets_assetmeterreading` | Monotonic meter reading entries |
| `AssetComponent` | `assets_assetcomponent` | Parent-child equipment assembly edges (`part_number` bridge to M09) |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/assets/`):** `models.py`, `workflow.py`, `attributes.py`, `hierarchy.py`, `health.py`, `services.py`, `selectors.py`, `serializers.py`, `forms.py`, `views.py`, `api_views.py`, `urls.py`, `permissions.py`, `navigation.py`, `admin.py`, `tests.py`, management command `seed_phase1_demo`.
* **Templates (`src/templates/assets/`):** `list.html`, `detail.html`, `form.html`, `categories.html`, `hierarchy_hub.html`, `component_list.html`, `start_inspection.html`, `_asset_modal.html`, `_detail_modal.html`, `_tree.html`, `_tree_branch.html`, `_tree_label.html`, `_tree_node.html`.
* **Web UI Routes:** `/app/assets/` (`new/`, `<id>/`, `<id>/edit/`, `<id>/documents/`, `<id>/meters/new/`, `<id>/components/add/`, `<id>/transition/<action>/`, `<id>/tree/`, `<id>/inspect/`, `categories/`, `hierarchy/`, `components/`), `/app/components/...`, `/app/meters/<id>/...`
* **REST API Routes:** `/api/v1/assets/` (`/{id}/history/`, `/{id}/location-history/`, `/{id}/documents/`, `/{id}/components/`, `/{id}/tree/`, `/{id}/transition/`, `/{id}/qr/`, `/{id}/validate/`), `/api/v1/asset-categories/`, `/api/v1/asset-components/` (`/{id}/move/`, `/{id}/replace/`), `/api/v1/asset-meters/` (`/{id}/readings/`, `/{id}/activate/`, `/{id}/deactivate/`)
* **Permissions (all site-scoped):** `asset.view`, `asset.create`, `asset.update`, `asset.change_status`, `asset.category.manage`, `asset.hierarchy.manage`, `asset.meter.record`, `asset.document.manage`, `asset.history.view`.

---

## 4. Verification

```bash
python -m pytest src/apps/assets/tests.py tests/test_assets.py tests/test_hierarchy_phases.py tests/test_hierarchy_ui.py tests/test_asset_workflow_validations.py -v
```
Related docs: [M02_ASSET_REGISTRY.md](../../../docs/modules/M02_ASSET_REGISTRY.md), [M03_ASSET_HIERARCHY.md](../../../docs/modules/M03_ASSET_HIERARCHY.md), [END_TO_END_ASSET_REGISTRY_TO_HIERARCHY_WORKFLOW.md](../../../docs/modules/END_TO_END_ASSET_REGISTRY_TO_HIERARCHY_WORKFLOW.md).
