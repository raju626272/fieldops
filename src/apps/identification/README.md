# FON-M12: QR & Barcode Asset Identification (`apps.identification`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Generates opaque non-secret QR/Barcode tokens for physical equipment labels and resolves scans directly to secure asset profiles or incident reporting.

---

## 1. Responsibilities & Core Architecture

* **Opaque Label Tokens (`models.py`, `services.py`):** Generates globally unique opaque tokens (`QR` 128-bit URL-safe, `BARCODE` 12-char Code 128) encoding `<host>/app/s/<token>/` without exposing internal DB IDs or tenant slugs. Partial unique indexes allow at most one active QR and one active barcode per asset.
* **SVG / PNG / Printable Labels (`services.py`, `views.py`):** Renders clean inline SVG, PNG downloads, and printable equipment labels (`render_qr_svg`, `render_qr_png`, `render_barcode_svg`).
* **Tenant-Scoped Scan Resolution & Audit:** Scans require an authenticated session or Bearer JWT, verify tenant membership and site-scoped `asset.view` permission, enforce per-user failed-scan rate limits (`TokenResolveRateThrottle`), and log `ScanEvent` plus `AuditLog` entries (`qr.scan_unknown`, `qr.scan_denied`, `qr.scan_revoked`) using token fingerprints rather than raw tokens.

---

## 2. Models & Schema (`3` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `AssetIdentifier` | `identification_assetidentifier` | Active/revoked opaque QR or Barcode token linked to an `Asset` |
| `ScanEvent` | `identification_scanevent` | Append-only scan audit record optionally linked to created `ServiceRequest` |

---

## 3. Package Layout, Endpoints & Permissions

* **Source (`src/apps/identification/`):** `models.py`, `services.py`, `selectors.py`, `forms.py`, `views.py`, `api_views.py`, `urls.py`, `permissions.py`, `navigation.py`.
* **Templates (`src/templates/identification/`):** `_panel.html`, `label.html`, `scan.html`, `resolved.html`, `scan_report.html`, `not_found.html`.
* **Web UI Routes:** `/app/scan/`, `/app/s/<str:token>/`, `/app/s/<str:token>/report/`, `/app/assets/<uuid:pk>/label/`, `/app/assets/<uuid:pk>/labels/panel/`, `/app/assets/<uuid:pk>/labels/<kind>/<fmt>/`
* **REST API Routes:** `/api/v1/asset-identifiers/`, `/api/v1/asset-identifiers/{id}/replace/`, `/api/v1/asset-identifiers/{id}/revoke/`, `/api/v1/asset-identifiers/resolve/`
* **Permissions (site-scoped):** `qr.view`, `qr.generate`, `qr.scan` (combined with `asset.view` / `incident.create` on resolution/reporting).

---

## 4. Verification

```bash
python -m pytest tests/test_identification.py tests/test_scan_to_incident.py -v
```
Related docs: [M12_QR_BARCODE.md](../../../docs/modules/M12_QR_BARCODE.md), [DECISIONS.md](../../../docs/DECISIONS.md) (`D-050`).
