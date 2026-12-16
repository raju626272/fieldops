# Dashboards & Analytics Module (`apps.dashboards`)

Computes operational KPIs (backlog, PM compliance, downtime, MTTR/MTBF, technician utilization, SLA compliance, inventory consumption, contract coverage) and persists scheduled `ReportSnapshot` archives.

## Structure & Migrations

- **Package:** `src/apps/dashboards/` (`apps.dashboards`)
- **Python modules:** `__init__.py`, `api_urls.py`, `api_views.py`, `apps.py`, `forms.py`, `metrics.py`, `models.py`, `navigation.py`, `permissions.py`, `serializers.py`, `services.py`, `tasks.py`, `urls.py`, `views.py`
- **Migrations:** `5` (`src/apps/dashboards/migrations/`)
- **Templates:** `src/templates/dashboards/` (`_css_bars.html`, `_kpi_card.html`, `hub.html`, `my_work.html`, `snapshot_detail.html`, `snapshots_list.html`)

## Data Models

| Model | DB Table | Purpose |
|---|---|---|
| `ReportSnapshot` | `dashboards_reportsnapshot` | Immutable stored JSON KPI snapshot with period window and creator metadata |

## Permissions (Site-Scoped)

- `report.view`
- `report.create`

## Service & Metrics Layer (`services.py`, `metrics.py`)

- **Snapshots (`services.py`):** `create_report_snapshot`, `archive_snapshots_for_organization`, `get_snapshot_history`
- **KPI Catalog (`metrics.py`):** `KPI_DEFINITIONS` alongside section aggregators for operations, maintenance, assets, technician utilization, SLA, inventory, and contracts

## Async Tasks (`tasks.py`)

- `archive_periodic_report_snapshots`
- `archive_report_snapshots_for_org`

## Routes

### UI

- `/app/dashboards/`
- `/app/dashboards/my-work/`
- `/app/dashboards/snapshots/`, `/app/dashboards/snapshots/<pk>/`, `/app/dashboards/snapshots/<pk>/export/`
- `/app/snapshots/`

### API (`/api/v1/dashboards/`)

- `/api/v1/dashboards/`
- `/api/v1/dashboards/<section>/`
- `/api/v1/dashboards/snapshots/`

## Tests

- `tests/test_m14_dashboards.py`
- `tests/test_report_snapshots.py`
- `tests/test_dashboard_sidebar_rigor.py`
- `tests/test_api_query_budgets.py`

## Related Documentation

- [M14 Dashboards & Analytics Module Spec](../../../docs/modules/M14_DASHBOARDS.md)
- [Domain Model](../../../docs/DOMAIN_MODEL.md)
- [RBAC Matrix](../../../docs/RBAC_MATRIX.md)
