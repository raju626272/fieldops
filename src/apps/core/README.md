# Core Foundation (`apps.core`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Provides the shared multi-tenant data foundation, request/security middleware, sequence allocation, transactional webhook outbox, Redis-backed read cache, and health probes.

---

## 1. Responsibilities & Core Architecture

* **Fail-Closed Multi-Tenancy (`tenant.py`, `models.py`):** `TenantOwnedModel` binds records to an `organization` (`PROTECT` FK) via `TenantManager`, starting every request in `NO_TENANT` mode unless explicitly entered with `tenant_context(org)` or verified middleware/API context.
* **Tenant-Safe Gapless Document Numbering (`sequences.py`):** `DocumentSequence` allocates row-locked organization sequences (`INC-`, `SR-`, `WO-`).
* **Transactional Outbox & SSRF-Hardened Webhooks (`outbox.py`, `net.py`, `tasks.py`):** `IntegrationEvent` records are saved atomically inside domain transactions and dispatched asynchronously by Celery (`process_integration_events`) to `WebhookEndpoint` URLs verified against SSRF/DNS rebinding (`validate_webhook_url`) with HTTP 30x redirects blocked (`_NoRedirectHandler`) and HMAC-SHA256 payloads (`X-FieldOps-Signature`).
* **Versioned Read Cache (`read_cache.py`):** Tenant/user-versioned JSON API response caching with signal-driven invalidation across mutations.
* **Security, Middleware & Health (`csp.py`, `middleware.py`, `throttling.py`, `uploads.py`, `health.py`, `email.py`):** Content Security Policy headers + nonces, `X-Request-ID` logging correlation, `SessionIdleTimeoutMiddleware`, `SecurityCacheControlMiddleware`, DRF rate throttles (`SafeAnonRateThrottle`, `SafeUserRateThrottle`), file magic/size upload validation, Brevo HTTP email backend, and live/readiness probes.

---

## 2. Models & Schema (`7` migrations)

| Model | DB Table | Purpose |
|---|---|---|
| `DocumentSequence` | `core_documentsequence` | Per-organization atomic counter (`key`, `last_value`) |
| `IntegrationEvent` | `core_integrationevent` | Transactional outbox (`PENDING`, `PROCESSING`, `PUBLISHED`, `FAILED`) with retries |
| `WebhookEndpoint` | `core_webhookendpoint` | Organization webhook subscriber (`target_url`, `event_pattern`, HMAC `secret_token`) |

---

## 3. Package Layout

```text
src/apps/core/
├── api.py / api_views.py / apiutils.py   # DRF error envelope, IntegrationEvent/Webhook endpoints, helpers
├── csp.py / middleware.py / logging.py   # CSP nonce, RequestId, timezone, cache-control, idle timeout
├── email.py / uploads.py / throttling.py # BrevoAPIEmailBackend, MIME validation, rate throttles
├── health.py / net.py / schema*.py       # Health probes, trusted proxy IP & SSRF validators, OpenAPI hooks
├── models.py / tenant.py / workflow.py   # TenantOwnedModel, TenantManager, StateMachine base
├── outbox.py / read_cache.py / sequences.py
└── tasks.py                              # clear_expired_sessions, process_integration_events
```

---

## 4. Endpoints & Celery Tasks

* **Health Probes (Web & API):** `/health/live/`, `/health/ready/`, `/health/db/`, `/health/workers/`, `/health/email/`, `/api/v1/health/live/`, `/api/v1/health/ready/`
* **Outbox & Webhooks API:** `/api/v1/integration-events/` (`/{id}/`, `/{id}/retry/`), `/api/v1/webhooks/` (`/{id}/`), `/api/v1/schema/`
* **Celery Tasks:**
  * `apps.core.tasks.process_integration_events` (`process-integration-outbox`, routed to `integrations` queue; `30 s` default, `180 s` default on Render via `CELERY_OUTBOX_POLL_SECONDS`)
  * `apps.core.tasks.clear_expired_sessions` (`clear-expired-sessions`, daily)

---

## 5. Verification

```bash
python -m pytest tests/test_core.py tests/test_integration_events.py tests/test_outbox_rest_api.py tests/test_webhook_dispatcher.py tests/test_celery_schedule.py -v
```
Related docs: [ARCHITECTURE.md](../../../docs/ARCHITECTURE.md), [DOMAIN_MODEL.md](../../../docs/DOMAIN_MODEL.md), [DECISIONS.md](../../../docs/DECISIONS.md).
