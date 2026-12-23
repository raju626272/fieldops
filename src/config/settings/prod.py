import os
import sys

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False

# Copy shared base containers before overriding so importing prod never mutates base/test dicts.
DATABASES = {
    alias: {
        **cfg,
        "OPTIONS": dict(cfg.get("OPTIONS") or {}),
    }
    for alias, cfg in DATABASES.items()  # noqa: F405
}
ALLOWED_HOSTS = list(ALLOWED_HOSTS)  # noqa: F405
CSRF_TRUSTED_ORIGINS = list(CSRF_TRUSTED_ORIGINS)  # noqa: F405

# Shared psycopg connection pool for the threaded web process. Without it every Gunicorn thread keeps its own
# connection and reconnects when it expires, so requests pay the TCP/TLS/auth handshake. Opt-in because a pool
# must not be inherited across a prefork Celery worker; scripts/render_start.py enables it for the web child only.
DATABASES["default"]["OPTIONS"].setdefault(  # noqa: F405
    "connect_timeout",
    env_int("DB_CONNECT_TIMEOUT", 5, minimum=1),  # noqa: F405
)
if env_bool("DB_TCP_KEEPALIVES", True):  # noqa: F405
    DATABASES["default"]["OPTIONS"].setdefault("keepalives", 1)  # noqa: F405
    DATABASES["default"]["OPTIONS"].setdefault("keepalives_idle", env_int("DB_KEEPALIVES_IDLE", 30, minimum=5))  # noqa: F405
    DATABASES["default"]["OPTIONS"].setdefault("keepalives_interval", env_int("DB_KEEPALIVES_INTERVAL", 10, minimum=2))  # noqa: F405
    DATABASES["default"]["OPTIONS"].setdefault("keepalives_count", env_int("DB_KEEPALIVES_COUNT", 3, minimum=1))  # noqa: F405

if env_bool("DB_POOL", False):  # noqa: F405
    DATABASES["default"]["CONN_MAX_AGE"] = 0  # noqa: F405  (Django requires this with a pool)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True  # noqa: F405  (pool replaces connections the server dropped)
    DATABASES["default"]["OPTIONS"]["pool"] = {  # noqa: F405
        "min_size": env_int("DB_POOL_MIN_SIZE", 2, minimum=1),  # noqa: F405
        "max_size": env_int("DB_POOL_MAX_SIZE", 12, minimum=2),  # noqa: F405
        "max_idle": env_int("DB_POOL_MAX_IDLE", 120, minimum=15),  # noqa: F405
        "max_lifetime": env_int("DB_POOL_MAX_LIFETIME", 1800, minimum=60),  # noqa: F405
        "timeout": env_int("DB_POOL_TIMEOUT", 10, minimum=2),  # noqa: F405
    }

# TLS terminates at the edge in production. The local HTTP verification stack sets these to false.
SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)  # noqa: F405
_secure_cookies = env_bool("DJANGO_SECURE_COOKIES", True)  # noqa: F405
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SESSION_COOKIE_SECURE = _secure_cookies
CSRF_COOKIE_SECURE = _secure_cookies
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 365 if _secure_cookies else 0
SECURE_HSTS_INCLUDE_SUBDOMAINS = _secure_cookies
SECURE_HSTS_PRELOAD = _secure_cookies

# Render deployment automatic hosts & CSRF trust
render_hostname = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if render_hostname:
    if render_hostname not in ALLOWED_HOSTS:
        ALLOWED_HOSTS.append(render_hostname)
    trusted = f"https://{render_hostname}"
    if trusted not in CSRF_TRUSTED_ORIGINS:
        CSRF_TRUSTED_ORIGINS.append(trusted)

# The production Render service. Any other Render hostname is added above from RENDER_EXTERNAL_HOSTNAME.
if "https://fieldops-9j45.onrender.com" not in CSRF_TRUSTED_ORIGINS:
    CSRF_TRUSTED_ORIGINS.append("https://fieldops-9j45.onrender.com")
if "fieldops-9j45.onrender.com" not in ALLOWED_HOSTS:
    ALLOWED_HOSTS.append("fieldops-9j45.onrender.com")

# In Render environment, trust 1 proxy hop to resolve true client IP
TRUSTED_PROXY_COUNT = int(env('TRUSTED_PROXY_COUNT', '1'))

# F-03: Refuse to run production web/worker processes with an in-memory Celery broker
_BUILD_OR_CHECK_COMMANDS = {"collectstatic", "check", "makemigrations", "spectacular"}
if not any(cmd in sys.argv for cmd in _BUILD_OR_CHECK_COMMANDS) and CELERY_BROKER_URL.startswith("memory://"):  # noqa: F405
    raise ImproperlyConfigured("CELERY_BROKER_URL cannot use memory:// in production.")
