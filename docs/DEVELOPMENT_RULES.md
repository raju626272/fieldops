# Development rules

Short reference for contributors.

- **Git:** `main` (release), `dev` (integration), `feat/*`, `fix/*`, `docs/*`. Open PRs into `dev` or `main`. Write clear commit messages noting the functional change and requirement ID where applicable.
- **Migrations:** Each app owns its tables. Never edit or delete an applied migration; add a new migration for any schema change. Verify with `python manage.py makemigrations --check --dry-run`.
- **Tests:** Run against a dedicated local PostgreSQL database, never production Supabase. Every sensitive endpoint needs tests for allowed role, wrong role, unauthenticated, wrong org, wrong site/object, and invalid state. Add IDOR tests for new detail routes.
- **Auth & integration tests:** Use a CSRF-enforcing client (`Client(enforce_csrf_checks=True)` with GET-then-POST and Origin), cover `FieldOpsArgon2PasswordHasher` (Argon2id), create accounts through the real command/service path, include at least two users sharing an IP, and simulate a proxy (`REMOTE_ADDR` + `X-Forwarded-For`). Lockout tests must check the stored key, the `429` response/page, and that other users stay unlocked.
- **Operator commands:** Never pass passwords on the command line or in double-quoted PowerShell strings (see `D-024`).
- **Security:** Do not commit secrets (`.env` is ignored). Upload files only through `files.services.attach`. Do not pass user input to `|safe` or `mark_safe`. Redirect only to relative URLs.
- **API:** Prefix endpoints with `/api/v1/`, use `TenantAPIMixin` and `permission_map`, paginate via `StandardPagination`, return errors in the standard envelope, and keep drf-spectacular annotations accurate.
- **UI:** Extend `shell.html`, reuse `components/`, register navigation entries in `<app>/navigation.py`, and use POST + CSRF (+ `data-confirm` for destructive actions) on state-changing controls.
- **Sample data:** Keep demo/seed data in management commands or `scripts/seed_demo_data.py`; do not substitute seeded data for real query logic.
- **CI note:** `.github/workflows/ci.yml` currently runs SonarQube Cloud only (when `SONAR_TOKEN` is set). Run `ruff check`, `makemigrations --check --dry-run`, `check --deploy`, `spectacular --validate`, and `pytest` locally before merging.
