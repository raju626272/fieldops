# Client Portal Module (`apps.portal`)

Provides external client/requester authentication boundaries, scoped asset access grants, QR/token resolution, service request submission and tracking, and closure confirmation/reopen workflows.

## Structure & Migrations

- **Package:** `src/apps/portal/` (`apps.portal`)
- **Python modules:** `__init__.py`, `admin.py`, `api_urls.py`, `api_views.py`, `apps.py`, `forms.py`, `models.py`, `navigation.py`, `permissions.py`, `selectors.py`, `services.py`, `urls.py`, `views.py`
- **Migrations:** `8` (`src/apps/portal/migrations/`)
- **Templates:** `src/templates/portal/` (`account_edit.html`, `accounts_list.html`, `dashboard.html`, `request_create.html`, `request_detail.html`, `requests_list.html`, `scan.html`, `scan_not_found.html`, `scan_report.html`, `scan_resolved.html`)

## Data Models

| Model | DB Table | Purpose |
|---|---|---|
| `PortalAccount` | `portal_portalaccount` | Links external requester user to organization, default site, and portal status |
| `PortalClosureConfirmation` | `portal_portalclosureconfirmation` | Records client acceptance or reopen feedback on resolved requests |
| `PortalAssetGrant` | `portal_portalassetgrant` | Fine-grained asset visibility grants per portal account |

## Permissions (Site-Scoped)

- `portal.manage`
- `portal.request.view`
- `portal.request.create`
- `portal.request.confirm`

## Service Layer (`services.py`)

- **Access & Identity:** `verify_portal_access`, `verify_portal_request_create_access`, `verify_portal_request_confirm_access`, `is_portal_client`
- **Requests & Closure:** `create_portal_service_request`, `confirm_portal_request_closure`, `reopen_portal_service_request`
- **Portal Account & Asset Grants:** `create_portal_account`, `enable_portal_account`, `disable_portal_account`, `toggle_portal_account`, `update_portal_account`, `grant_portal_asset`, `revoke_portal_asset`, `sync_portal_grants_for_account`, `sync_portal_grants_for_asset`, `resolve_portal_token`

## Management Commands

- `python manage.py grant_portal_assets`

## Routes

### UI (`/app/portal/`)

- `/app/portal/`, `/app/portal/requests/`, `/app/portal/requests/new/`, `/app/portal/requests/<pk>/`
- `/app/portal/requests/<pk>/comments/`, `/app/portal/requests/<pk>/confirm/`, `/app/portal/requests/<pk>/reopen/`
- `/app/portal/accounts/`
- `/app/portal/scan/`, `/app/portal/s/<token>/`

### API (`/api/v1/portal/` and `/api/v1/client/`)

Both prefixes expose `me/`, `status/`, `assets/`, `requests/`, `requests/<pk>/`, `requests/<pk>/status/`, `requests/<pk>/confirm/`, `requests/<pk>/reopen/`, `accounts/`, `accounts/<pk>/toggle/`. Additional administrative endpoint: `/api/v1/portal-accounts/`.

## Tests

- `tests/test_portal_auth.py`
- `tests/test_portal_request_creation.py`
- `tests/test_portal_request_tracking.py`
- `tests/test_portal_closure_confirmation.py`
- `tests/test_portal_and_auth_bugfixes.py`
- `tests/test_portal_m13_remediation_regressions.py`
- `tests/test_portal_asset_association.py`

## Related Documentation

- [M13 Client Portal Module Spec](../../../docs/modules/M13_CLIENT_PORTAL.md)
- [Domain Model](../../../docs/DOMAIN_MODEL.md)
- [RBAC Matrix](../../../docs/RBAC_MATRIX.md)
