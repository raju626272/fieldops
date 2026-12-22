"""Session user caching middleware backed by the version-invalidated auth user cache."""
from __future__ import annotations

from django.conf import settings
from django.contrib.auth import (
    BACKEND_SESSION_KEY,
    HASH_SESSION_KEY,
    _get_user_session_key,
    load_backend,
)
from django.contrib.auth import (
    get_user as django_get_user,
)
from django.contrib.auth.middleware import AuthenticationMiddleware
from django.utils.crypto import constant_time_compare
from django.utils.functional import SimpleLazyObject

from .jwt_revocation import get_cached_jwt_user

_MODEL_BACKEND = "django.contrib.auth.backends.ModelBackend"


def _get_cached_session_user(request):
    if not hasattr(request, "_cached_user"):
        request._cached_user = _resolve_session_user(request)
    return request._cached_user


def _resolve_session_user(request):
    if getattr(settings, "READ_CACHE_ENABLED", False):
        try:
            user_id = _get_user_session_key(request)
            backend_path = request.session[BACKEND_SESSION_KEY]
        except KeyError:
            return django_get_user(request)
        if backend_path == _MODEL_BACKEND and backend_path in settings.AUTHENTICATION_BACKENDS:
            backend = load_backend(backend_path)
            user = get_cached_jwt_user(user_id, lambda: backend.get_user(user_id))
            if user is not None and hasattr(user, "get_session_auth_hash"):
                session_hash = request.session.get(HASH_SESSION_KEY)
                if session_hash and constant_time_compare(session_hash, user.get_session_auth_hash()):
                    return user
    return django_get_user(request)


class FieldOpsAuthenticationMiddleware(AuthenticationMiddleware):
    """Drop-in replacement for AuthenticationMiddleware that caches active ModelBackend users."""

    def process_request(self, request):
        if not hasattr(request, "session"):
            return super().process_request(request)
        request.user = SimpleLazyObject(lambda: _get_cached_session_user(request))
