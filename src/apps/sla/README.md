# SLA & Escalation Module (`apps.sla`)

Manages SLA profiles, priority targets, business-hour calendars, escalation rules, pause/resume tracking events, breach records, and automated SLA monitoring.

## Structure & Migrations

- **Package:** `src/apps/sla/` (`apps.sla`)
- **Python modules:** `__init__.py`, `api_views.py`, `apps.py`, `calendar.py`, `forms.py`, `models.py`, `navigation.py`, `permissions.py`, `selectors.py`, `services.py`, `tasks.py`, `tests.py`, `urls.py`, `views.py`
- **Migrations:** `10` (`src/apps/sla/migrations/`)
- **Templates:** `src/templates/sla/` (`_header_badge.html`, `_panel.html`, `_tabs.html`, `breaches.html`, `profile_detail.html`, `profile_form.html`, `profiles.html`, `tracking_detail.html`, `trackings.html`)

## Data Models

| Model | DB Table | Purpose |
|---|---|---|
| `SLAProfile` | `sla_slaprofile` | Organization/site SLA policy configuration |
| `SLATarget` | `sla_slatarget` | Priority-specific response and resolution target durations |
| `EscalationRule` | `sla_escalationrule` | Threshold-based notification and escalation rules |
| `SLATracking` | `sla_slatracking` | Active/paused/breached SLA clock state per service request or work order |
| `SLAEvent` | `sla_slaevent` | Timeline of SLA lifecycle and escalation events |
| `SLAPauseEvent` | `sla_slapauseevent` | Recorded hold/awaiting-client pause intervals excluded from elapsed SLA time |
| `SLABreach` | `sla_slabreach` | Immutable breach records with acknowledgement workflow |

## Permissions (Site-Scoped)

- `sla.view`
- `sla.manage`
- `sla.process`
- `sla.acknowledge`

## Service Layer (`services.py`)

- **Profiles, Targets & Rules:** `create_profile`, `update_profile`, `set_profile_active`, `set_target`, `remove_target`, `create_rule`, `update_rule`, `delete_rule`
- **Lifecycle Hooks:** `on_request_created`, `on_work_order_created`, `on_request_status_changed`, `on_request_updated`, `on_work_order_updated`, `on_work_order_changed`
- **Monitoring & Breach Handling:** `process_tracking`, `process_organization`, `acknowledge_breach`

## Async Tasks & Management Commands

- **Celery tasks (`tasks.py`):** `fan_out_sla_monitor`, `monitor_sla`, `monitor_sla_for_org`
- **Management command:** `python manage.py seed_sla_demo`

## Routes

### UI (`/app/sla/`)

- `/app/sla/profiles/`
- `/app/sla/trackings/`
- `/app/sla/breaches/`
- `/app/sla/process/`

### API (`/api/v1/`)

- `/api/v1/sla-profiles/` (alias: `/api/v1/slas/`)
- `/api/v1/sla-trackings/` with actions `/{id}/events/` and `process/`
- `/api/v1/sla-breaches/` (alias: `/api/v1/breaches/`) with action `/{id}/acknowledge/`
- `/api/v1/sla-escalations/` (alias: `/api/v1/escalations/`)
- `/api/v1/sla-metrics/`

## Tests

- `src/apps/sla/tests.py`
- `tests/test_sla_business_hours.py`
- `tests/test_sla_hold_pause.py`
- `tests/test_sla_prd_closure.py`
- `tests/test_bug_003_sla_service_manager_workflow.py`
- `tests/test_celery_schedule.py`
- `tests/test_performance_optimizations_v2.py`

## Related Documentation

- [M11 SLA & Escalation Module Spec](../../../docs/modules/M11_SLA_ESCALATION.md)
- [Domain Model](../../../docs/DOMAIN_MODEL.md)
- [RBAC Matrix](../../../docs/RBAC_MATRIX.md)
