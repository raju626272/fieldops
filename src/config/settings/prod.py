import os
import sys

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F401,F403

DEBUG = False

# Shared psycopg connection pool for the threaded web process. Without it every Gunicorn thread keeps its own
# connection and reconnects when it expires, so requests pay the TCP/TLS/auth handshake. Opt-in because a pool
# must not be inherited across a prefork Celery worker; scripts/render_start.py enables it for the web child only.
if env_bool("DB_POOL", False):  # noqa: F405
    DATABASES["default"]["CONN_MAX_AGE"] = 0  # noqa: F405  (Django requires this with a pool)
    DATABASES["default"]["CONN_HEALTH_CHECKS"] = True  # noqa: F405  (pool replaces connections the server dropped)
    DATABASES["default"]["OPTIONS"]["pool"] = {  # noqa: F405
        "min_size": env_int("DB_POOL_MIN_SIZE", 2, minimum=1),  # noqa: F405
        "max_size": env_int("DB_POOL_MAX_SIZE", 8, minimum=2),  # noqa: F405
        "max_idle": 600,
        "timeout": 10,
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
