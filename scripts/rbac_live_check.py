#!/usr/bin/env python
"""Live RBAC verification script for FieldOps Nexus (replays tests/rbac/rbac_expected_matrix.csv).

Reads credentials strictly from environment variables (or a git-ignored JSON/env file via
--creds-file): never embeds or prints secrets. Enforces the same strict rules as
tests/rbac/test_rbac_matrix.py (ALLOW == 200/201; DENY == 401/403 or UI redirect away, never 200).

Usage:
    FIELDOPS_BASE_URL=https://fieldops-9j45.onrender.com \
    FIELDOPS_RBAC_PASSWORD=... \
    python scripts/rbac_live_check.py
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from http.cookiejar import CookieJar
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MATRIX = REPO_ROOT / "tests" / "rbac" / "rbac_expected_matrix.csv"

ROLE_ENV_KEYS = {
    "Platform Super Admin": "FIELDOPS_PLATFORM_ADMIN_EMAIL",
    "Organization Owner": "FIELDOPS_OWNER_EMAIL",
    "Service Dispatcher": "FIELDOPS_DISPATCHER_EMAIL",
    "Asset Manager": "FIELDOPS_ASSET_MANAGER_EMAIL",
    "Maintenance Planner": "FIELDOPS_PLANNER_EMAIL",
    "Maintenance Supervisor": "FIELDOPS_SUPERVISOR_EMAIL",
    "Lead Field Technician": "FIELDOPS_TECHNICIAN_EMAIL",
    "Stores / Inventory Manager": "FIELDOPS_STORES_EMAIL",
    "Service & SLA Manager": "FIELDOPS_SERVICE_MANAGER_EMAIL",
    "Compliance & Audit Officer": "FIELDOPS_AUDITOR_EMAIL",
    "Client / Requester": "FIELDOPS_CLIENT_EMAIL",
}

ROLE_PASSWORD_ENV_KEYS = {
    "Platform Super Admin": "FIELDOPS_PLATFORM_ADMIN_PASSWORD",
    "Organization Owner": "FIELDOPS_OWNER_PASSWORD",
    "Service Dispatcher": "FIELDOPS_DISPATCHER_PASSWORD",
    "Asset Manager": "FIELDOPS_ASSET_MANAGER_PASSWORD",
    "Maintenance Planner": "FIELDOPS_PLANNER_PASSWORD",
    "Maintenance Supervisor": "FIELDOPS_SUPERVISOR_PASSWORD",
    "Lead Field Technician": "FIELDOPS_TECHNICIAN_PASSWORD",
    "Stores / Inventory Manager": "FIELDOPS_STORES_PASSWORD",
    "Service & SLA Manager": "FIELDOPS_SERVICE_MANAGER_PASSWORD",
    "Compliance & Audit Officer": "FIELDOPS_AUDITOR_PASSWORD",
    "Client / Requester": "FIELDOPS_CLIENT_PASSWORD",
}


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http_call(opener, method: str, url: str, *, data=None, headers=None, timeout: int = 90):
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, resp.headers, resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return exc.code, exc.headers, body


def _resolve_safe_file(
    raw_path: str,
    *,
    allowed_roots: tuple[Path, ...],
    allowed_suffixes: tuple[str, ...],
) -> Path:
    if not raw_path or "\x00" in raw_path:
        raise ValueError(f"Invalid file path: {raw_path!r}")
    candidate = Path(raw_path).expanduser().resolve()
    if candidate.suffix.lower() not in allowed_suffixes:
        raise ValueError(f"Unsupported file extension for {candidate.name!r}; expected {allowed_suffixes}.")
    if not any(candidate.is_relative_to(root.resolve()) for root in allowed_roots):
        raise ValueError(f"Path {candidate} is outside allowed directories.")
    if not candidate.is_file():
        raise FileNotFoundError(f"File not found: {candidate}")
    return candidate


def _load_creds(creds_file: str | None) -> dict[str, tuple[str, str]]:
    file_map: dict = {}
    if creds_file:
        safe_creds_path = _resolve_safe_file(
            creds_file,
            allowed_roots=(REPO_ROOT, Path.cwd()),
            allowed_suffixes=(".json",),
        )
        file_map = json.loads(safe_creds_path.read_text(encoding="utf-8"))
    shared_pw = os.environ.get("FIELDOPS_RBAC_PASSWORD") or file_map.get("default_password", "")
    out: dict[str, tuple[str, str]] = {}
    for role_label, email_var in ROLE_ENV_KEYS.items():
        pw_var = ROLE_PASSWORD_ENV_KEYS[role_label]
        email = os.environ.get(email_var) or (file_map.get(role_label) or {}).get("email", "")
        pw = os.environ.get(pw_var) or (file_map.get(role_label) or {}).get("password", "") or shared_pw
        if email and pw:
            out[role_label] = (email, pw)
    return out


def _login_web(base_url: str, email: str, password: str):
    jar = CookieJar()
    follow_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    raw_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar), _NoRedirect())

    status, _, body = _http_call(follow_opener, "GET", f"{base_url}/accounts/login/")
    if status != 200:
        raise RuntimeError(f"Login page returned HTTP {status}")

    csrf = ""
    for c in jar:
        if "csrftoken" in c.name:
            csrf = c.value
            break
    if not csrf:
        import re
        m = re.search(r'name=["\']csrfmiddlewaretoken["\']\s+value=["\']([^"\']+)["\']', body)
        csrf = m.group(1) if m else ""

    form = urllib.parse.urlencode({
        "csrfmiddlewaretoken": csrf,
        "username": email,
        "password": password,
    }).encode("utf-8")
    code, headers, _ = _http_call(
        raw_opener,
        "POST",
        f"{base_url}/accounts/login/",
        data=form,
        headers={
            "Content-Type": "application/x-www-form-urlencoded",
            "Referer": f"{base_url}/accounts/login/",
        },
    )
    if code not in (302, 303):
        raise RuntimeError(f"Web login failed (HTTP {code})")
    return raw_opener


def _login_jwt(base_url: str, email: str, password: str) -> tuple[str, str]:
    opener = urllib.request.build_opener()
    payload = json.dumps({"email": email, "password": password}).encode("utf-8")
    code, _, body = _http_call(
        opener,
        "POST",
        f"{base_url}/api/v1/auth/login/",
        data=payload,
        headers={"Content-Type": "application/json"},
    )
    if code != 200:
        raise RuntimeError(f"API login failed (HTTP {code})")
    data = json.loads(body)
    token = data.get("access") or data.get("token") or (data.get("tokens") or {}).get("access", "")
    org_slug = (data.get("organization") or {}).get("slug") or ""
    if not org_slug:
        orgs = data.get("organizations") or []
        if orgs:
            org_slug = orgs[0].get("slug", "")
    return token, org_slug


def main() -> int:
    parser = argparse.ArgumentParser(description="Live strict RBAC matrix verifier.")
    parser.add_argument("--base-url", default=os.environ.get("FIELDOPS_BASE_URL", ""))
    parser.add_argument("--matrix", default=str(DEFAULT_MATRIX))
    parser.add_argument("--creds-file", default=os.environ.get("FIELDOPS_RBAC_CREDS_FILE", ""))
    parser.add_argument("--delay", type=float, default=0.55, help="Minimum seconds between requests (default: 0.55)")
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")
    if not base_url:
        print("Set FIELDOPS_BASE_URL or pass --base-url.", file=sys.stderr)
        return 2

    creds = _load_creds(args.creds_file or None)
    missing = [r for r in ROLE_ENV_KEYS if r not in creds]
    if missing:
        print(f"Missing credentials for roles: {missing}. Supply FIELDOPS_<ROLE>_EMAIL/PASSWORD or --creds-file.", file=sys.stderr)
        return 2

    probe_opener = urllib.request.build_opener()
    h_code, _, h_body = _http_call(probe_opener, "GET", f"{base_url}/health/live/")
    print(f"/health/live/ -> HTTP {h_code}: {h_body.strip()}")

    web_sessions = {}
    api_sessions = {}
    for role_label, (email, pw) in creds.items():
        web_sessions[role_label] = _login_web(base_url, email, pw)
        time.sleep(args.delay)
        api_sessions[role_label] = _login_jwt(base_url, email, pw)
        time.sleep(args.delay)

    matrix_path = _resolve_safe_file(
        args.matrix,
        allowed_roots=(REPO_ROOT, Path.cwd()),
        allowed_suffixes=(".csv",),
    )
    with matrix_path.open(encoding="utf-8") as matrix_fh:
        rows = list(csv.DictReader(matrix_fh))
    failures = 0
    total = 0
    print(f"{'TC_ID':<10} {'ROLE':<28} {'KIND':<5} {'EXPECT':<7} {'HTTP':<5} {'VERDICT'}")
    for row in rows:
        if row["kind"] not in ("ui", "api"):
            continue
        if row["method"].upper() != "GET":
            # Read-only by default for live environments (skip mutating POST unless explicitly safe)
            continue
        total += 1
        role_label = row["role"]
        path = row["path"]
        expect = row["expect"]

        if row["kind"] == "ui":
            code, headers, _ = _http_call(web_sessions[role_label], "GET", f"{base_url}{path}")
            if expect == "ALLOW":
                ok = code == 200
            else:
                loc = headers.get("Location", "") if headers else ""
                ok = code in (401, 403) or (code in (301, 302, 303) and not loc.rstrip("/").endswith(path.rstrip("/")))
        else:
            token, org_slug = api_sessions[role_label]
            hdrs = {"Authorization": f"Bearer {token}"}
            if org_slug and role_label != "Platform Super Admin":
                hdrs["X-Organization"] = org_slug
            code, _, _ = _http_call(probe_opener, "GET", f"{base_url}{path}", headers=hdrs)
            ok = (code == 200) if expect == "ALLOW" else (code in (401, 403))

        verdict = "PASS" if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"{row['tc_id']:<10} {role_label:<28} {row['kind']:<5} {expect:<7} {code:<5} {verdict}")
        time.sleep(args.delay)

    print(f"Summary: {total - failures}/{total} PASS, {failures} FAIL")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
