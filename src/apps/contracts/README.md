# Contracts Module (`apps.contracts`)

Manages service providers, warranty/AMC/SLA coverage agreements, exclusions, covered asset mappings, coverage checks, mid-job coverage expiry detection, and scheduled renewal alerts.

## Structure & Migrations

- **Package:** `src/apps/contracts/` (`apps.contracts`)
- **Python modules:** `__init__.py`, `api_views.py`, `apps.py`, `exports.py`, `forms.py`, `models.py`, `navigation.py`, `permissions.py`, `selectors.py`, `services.py`, `tasks.py`, `urls.py`, `views.py`
- **Migrations:** `5` (`src/apps/contracts/migrations/`)
- **Templates:** `src/templates/contracts/` (`_asset_panel.html`, `_wo_panel.html`, `agreement.html`, `agreements.html`, `expiry.html`, `providers.html`)

## Data Models

| Model | DB Table | Purpose |
|---|---|---|
| `ServiceProvider` | `contracts_serviceprovider` | External vendor/contractor master per organization |
| `CoverageAgreement` | `contracts_coverageagreement` | Warranty, AMC, or service agreement terms, dates, and status |
| `CoverageExclusion` | `contracts_coverageexclusion` | Excluded failure modes, parts, or service categories |
| `CoveredAsset` | `contracts_coveredasset` | Asset-to-agreement entitlement mapping |
| `CoverageCheck` | `contracts_coveragecheck` | Audit record of coverage evaluations for work orders/assets |

## Permissions (Site-Scoped)

- `contract.view`
- `contract.create`
- `contract.update`
- `contract.check`

## Service Layer (`services.py`)

- **Providers:** `create_provider`, `update_provider`, `set_provider_active`
- **Agreements & Assets:** `create_agreement`, `update_agreement`, `add_asset`, `remove_asset`, `set_agreement_active`, `renew_agreement`
- **Coverage Evaluation & Alerts:** `evaluate`, `reference_date_for`, `record_check`, `run_alerts`, `check_coverage_expiry_mid_job`

## Async Tasks & Management Commands

- **Celery tasks (`tasks.py`):** `fan_out_renewal_alerts`, `send_renewal_alerts`, `send_renewal_alerts_for_org`
- **Management command:** `python manage.py cleanup_fuzzed_providers`

## Routes

### UI (`/app/contracts/`)

- `/app/contracts/agreements/new/`, `/app/contracts/agreements/<pk>/`, `/app/contracts/agreements/<pk>/edit/`
- `/app/contracts/agreements/<pk>/<action>/`, `/app/contracts/agreements/<pk>/download/`, `/app/contracts/agreements/<pk>/renew/`
- `/app/contracts/agreements/export/`, `/app/contracts/expiry/`
- `/app/contracts/providers/new/`, `/app/contracts/providers/<pk>/edit/`, `/app/contracts/providers/<pk>/active/`
- `/app/contracts/assets/<id>/panel/`, `/app/contracts/work-orders/<id>/panel/`

### API (`/api/v1/`)

- `/api/v1/coverage-agreements/` (aliases: `/api/v1/contracts/`, `/api/v1/agreements/`, `/api/v1/warranties/`) with actions `add-asset/`, `remove-asset/`, `deactivate/`, `reactivate/`, `renew/`, `download/`, `expiring/`, `export/`
- `/api/v1/contract-providers/` (alias: `/api/v1/providers/`)
- `/api/v1/coverage/`, `/api/v1/coverage-checks/`

## Tests

- `tests/test_contracts_export.py`
- `tests/test_coverage_automation.py`
- `tests/test_warranty_download.py`
- `tests/unit_spec/test_part3_inv_war_sla_qr_anl.py`
- `tests/qa_playwright/test_phase2_api_contracts.py`

## Related Documentation

- [M10 Warranty, AMC & Contract Module Spec](../../../docs/modules/M10_WARRANTY_AMC_CONTRACT.md)
- [Domain Model](../../../docs/DOMAIN_MODEL.md)
- [RBAC Matrix](../../../docs/RBAC_MATRIX.md)
