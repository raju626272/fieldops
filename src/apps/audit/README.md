# Audit & Compliance Module (`apps.audit`)

Provides append-only audit logging protected by PostgreSQL immutability triggers (`audit_auditlog_immutable`), compliance dashboards, formula-safe CSV/XLSX/PDF/ZIP exports with SHA-256 manifests, and work-order evidence packs.

## Structure & Migrations

- **Package:** `src/apps/audit/` (`apps.audit`)
- **Python modules:** `__init__.py`, `api_views.py`, `apps.py`, `evidence.py`, `exports.py`, `models.py`, `navigation.py`, `permissions.py`, `selectors.py`, `services.py`, `urls.py`, `views.py`
- **Migrations:** `4` (`src/apps/audit/migrations/`)
- **Templates:** `src/templates/audit/` (`list.html`, `detail.html`, `reports.html`)

## Data Models

| Model | DB Table | Purpose |
|---|---|---|
| `AuditLog` | `audit_auditlog` | Append-only event stream recording actor, action, target, IP, and before/after diffs (PostgreSQL trigger `audit_auditlog_immutable` blocks `UPDATE`/`DELETE`) |

## Permissions (Site-Scoped)

- `audit.view`
- `audit.export`

## Service, Evidence & Export Layer

- **Logging (`services.py`):** `snapshot`, `site_of`, `client_ip`, `record`
- **Evidence Packs (`evidence.py`):** `build` (compiles work-order lifecycle, approvals, checklist, labor, parts, and audit chain)
- **Exports (`exports.py`):** CSV, XLSX, PDF, and ZIP export generators with spreadsheet formula neutralization and SHA-256 verification manifests

## Routes

### UI (`/app/audit/`)

- `/app/audit/`, `/app/audit/<pk>/`
- `/app/audit/reports/`
- `/app/audit/export/`
- `/app/audit/evidence/work-order/`

### API (`/api/v1/audit-logs/`)

- `/api/v1/audit-logs/`, `/api/v1/audit-logs/{id}/`
- `/api/v1/audit-logs/reports/`
- `/api/v1/audit-logs/export/`
- `/api/v1/audit-logs/evidence/`
- `/api/v1/audit-logs/metrics/`

## Tests

- `tests/test_audit.py`
- `tests/test_m15_audit.py`
- `tests/test_m15_dashboard_and_reports.py`
- `tests/test_audit_hardening_remediation.py`
- `tests/test_db_role_hardening.py`

## Related Documentation

- [M15 Audit & Compliance Module Spec](../../../docs/modules/M15_AUDIT.md)
- [Domain Model](../../../docs/DOMAIN_MODEL.md)
- [RBAC Matrix](../../../docs/RBAC_MATRIX.md)
