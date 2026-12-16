# Identity, Authentication & Session Lifecycle (`apps.accounts`)

Part of **FieldOps Nexus ERP** (`HPE-PRD-2026-FOPS02`). Owns global user identity (`accounts.User`), password hashing, invitation/activation links, brute-force lockout protection, session management, and JWT issuance/revocation.

---

## 1. Responsibilities & Core Architecture

* **Single Global User Identity (`models.py`):** Email is the unique login identifier (`USERNAME_FIELD = "email"`, case-insensitive functional unique constraint). Platform super-admin privileges (`is_platform_admin`) remain strictly separate from per-organization memberships.
* **OWASP Argon2id Password Hashing (`hashers.py`):** `FieldOpsArgon2PasswordHasher` (`19 MiB`, `2` iterations, parallelism `1`) wrapped with a bounded concurrency semaphore (`ARGON2_MAX_CONCURRENT`, default `4`, set to `2` in `render.yaml`) to avoid OOM spikes inside 512 MiB containers.
* **Brute-Force & Lockout Controls (`api.py`, `views.py`):** Enforces DRF scoped login/refresh throttles (`10/min` login, `60/min` refresh), web login IP failure throttling, and `django-axes` (`username + ip_address` HTTP 429 lockout; uses Redis `AxesCacheHandler` when `REDIS_URL` is configured).
* **JWT Revocation (`auth.py`, `jwt_revocation.py`):** `FieldOpsJWTAuthentication` checks both per-token JTI blacklists and user-level revocation timestamps cached in Redis/default cache.
* **Audit & Auth Signals (`signals.py`, `tasks.py`):** Records `auth.login`, `auth.logout`, and `auth.lockout` into `AuditLog`; sends invitation emails asynchronously via `apps.accounts.tasks.send_invitation_email`.

---

## 2. Models & Schema (`2` migrations)

| Model | DB Table | Key Fields |
|---|---|---|
| `User` | `accounts_user` | `id` (UUID), `email`, `full_name`, `is_active`, `is_platform_admin`, `password` |

---

## 3. Package Layout & Services

* **Source (`src/apps/accounts/`):** `models.py`, `hashers.py`, `auth.py`, `jwt_revocation.py`, `services.py` (`activation_url`, `password_reset_url`, `queue_invitation_email`, `activate_pending_memberships`), `forms.py`, `views.py`, `api.py`, `urls.py`, `api_urls.py`, `signals.py`, `tasks.py`, plus management commands `diagnose_login` and `seed_user_roles`.
* **Templates (`src/templates/accounts/`):** `login.html`, `locked.html`, `activate.html`, `client_register.html`, `profile.html`, `password_change.html`, `password_reset.html`, `password_reset_confirm.html`, `password_reset_done.html`.

---

## 4. Endpoints & RBAC

* **Web UI Routes:** `/accounts/login/`, `/accounts/logout/`, `/accounts/profile/`, `/accounts/activate/<uidb64>/<token>/`, `/accounts/password-change/`, `/accounts/password-reset/`, `/accounts/password-reset/<uidb64>/<token>/`
* **REST API Routes:** `/api/v1/auth/token/` (alias `/auth/token/`), `/api/v1/auth/token/refresh/` (`/auth/token/refresh/`), `/api/v1/auth/logout/` (`/auth/logout/`), `/api/v1/auth/me/` (`/auth/me/`)
* **Access Model:** Public authentication endpoints are protected by rate limits, CSRF, and `django-axes`; authenticated `/me/` and profile endpoints require a valid session or non-revoked JWT (`AllowAny` only on login/token/activation/reset views).

---

## 5. Verification

```bash
python -m pytest tests/test_login_integration.py tests/test_auth_defects_resolution.py tests/test_inactivity_auto_logout.py tests/test_account_validations.py tests/test_logout_feature.py -v
```
Related docs: [AUTH_RBAC_FOUNDATION.md](../../../docs/AUTH_RBAC_FOUNDATION.md), [RBAC_MATRIX.md](../../../docs/RBAC_MATRIX.md).
