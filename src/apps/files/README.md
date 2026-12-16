# Attachment Vault & Media Access Control (`apps.files`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Centralizes file upload validation, SHA-256 integrity hashing, private storage, and per-object authorization on every attachment download.

---

## 1. Responsibilities & Core Architecture

* **Centralized Attachment Pipeline (`services.py`, `models.py`):** Modules store evidence and documents solely through `files.services.attach(...)`, which delegates MIME/signature/size validation to `core.uploads`, computes `sha256`, captures uploader metadata, and persists `Attachment` inside the caller's tenant transaction.
* **Pluggable Target Authorization (`access.py`, `views.py`):** Modules register target authorization checkers (`files.access.register("app.model", checker)`). `download()` (`/app/files/<uuid:pk>/download/`) and `protected_media_serve()` (`/media/<path>`) verify session or `Authorization: Bearer` JWT authentication (query-string `?token=` JWTs are rejected), tenant isolation, and object/site permissions before streaming bytes.
* **Private Production Storage (`config/settings/base.py`):** Stores files on local disk in dev/test or private S3-compatible Supabase Storage (`fieldops-uploads`) in production, never exposing unauthenticated public media URLs.

---

## 2. Models & Schema (`1` migration)

| Model | DB Table | Key Fields |
|---|---|---|
| `Attachment` | `files_attachment` | `organization`, `content_type`, `object_id`, `file`, `original_name`, `content_type_header`, `size_bytes`, `sha256`, `read_permission`, `uploaded_by` |

---

## 3. Package Layout & Routes

* **Source (`src/apps/files/`):** `models.py`, `services.py`, `access.py`, `views.py`, `urls.py`, `apps.py`.
* **Routes:**
  * Authenticated download: `/app/files/<uuid:pk>/download/`
  * Protected media route: `/media/<path>` (`protected_media_serve` in [src/config/urls.py](../../config/urls.py))
* **Permissions Model:** Evaluates registered target checker (assets, work orders, incidents, checklists, client portal uploads) or falls back to `read_permission` with active membership/tenant scope.

---

## 4. Verification

```bash
python -m pytest tests/test_document_upload_validation.py tests/test_media_route_protection.py tests/test_security_audit_remediation.py tests/test_code_review_2026_12_07_bugs.py -v
```
Related docs: [DEPLOYMENT.md](../../../docs/DEPLOYMENT.md), [DECISIONS.md](../../../docs/DECISIONS.md) (`D-028`).
