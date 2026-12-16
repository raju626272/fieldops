# Notifications & Email Dispatch (`apps.notifications`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns in-app notification delivery, topbar unread badge polling, read/unread state, and asynchronous email notifications (`apps.core.email.BrevoAPIEmailBackend` or SMTP).

---

## 1. Responsibilities & Core Architecture

* **Unified Notification Dispatch (`services.py`):** `notify(organization, recipients, title, body, link, level, source, email=...)` creates organization-scoped `Notification` rows for each active recipient and queues email delivery (`send_notification_email`) for critical alerts (SLA breaches, escalations, portal updates) inside Celery.
* **Read Tracking (`services.py`, `views.py`, `api_views.py`):** `unread_count` and `mark_all_read` keep per-member notification state current without cross-tenant leakage.
* **HTMX Bell Center:** `/app/notifications/bell/` supplies live unread counts and recent items for the global header bell icon (marked passive so polling does not reset inactivity idle timeouts).

---

## 2. Models & Schema (`1` migration)

| Model | DB Table | Key Fields |
|---|---|---|
| `Notification` | `notifications_notification` | `organization`, `recipient`, `title`, `body`, `link`, `level`, `source`, `read_at` |

---

## 3. Package Layout, Endpoints & Celery Tasks

* **Source (`src/apps/notifications/`):** `models.py`, `services.py`, `views.py`, `api_views.py`, `urls.py`, `tasks.py`, `apps.py`.
* **Templates (`src/templates/notifications/`):** `list.html`, `_bell.html`.
* **Web UI Routes:** `/app/notifications/`, `/app/notifications/bell/`, `/app/notifications/<uuid:pk>/read/`, `/app/notifications/read-all/`
* **REST API Routes:** `/api/v1/notifications/`, `/api/v1/notifications/{id}/`, `/api/v1/notifications/{id}/read/`, `/api/v1/notifications/read-all/`
* **Celery Task:** `apps.notifications.tasks.send_notification_email`
* **Access Model:** Every user accesses only their own `Notification` rows within their active organization membership (`MEMBER_ONLY`).

---

## 4. Verification

```bash
python -m pytest tests/test_brevo_email_backend.py tests/test_portal_staff_notifications.py -v
```
Related docs: [FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md](../../../docs/FIELDOPS_NEXUS_MASTER_BUSINESS_WORKFLOW.md), [DEPLOYMENT.md](../../../docs/DEPLOYMENT.md).
