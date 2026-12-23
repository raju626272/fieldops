import time
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.core.cache import caches
from django.core.cache.backends.locmem import LocMemCache
from django.middleware.csrf import rotate_token
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie

from apps.audit import services as audit
from apps.core.net import axes_username, client_ip

from . import services
from .forms import EmailAuthenticationForm, ProfileForm, StyledPasswordChangeForm, StyledSetPasswordForm

_WEB_LOGIN_FALLBACK_CACHE = LocMemCache("fieldops-web-login-throttle", {})
_UNSAFE_NEXT_CHARS = frozenset({'"', "'", "<", ">", "\\", "\r", "\n"})


def _is_safe_next_url(request, target: str) -> bool:
    """Allow only internal relative paths with no HTML/script breakout characters."""
    if not target or not isinstance(target, str):
        return False
    if not target.startswith("/") or target.startswith("//"):
        return False
    if any(ch in _UNSAFE_NEXT_CHARS for ch in target):
        return False
    return url_has_allowed_host_and_scheme(
        target,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    )


def _web_login_ip_cache():
    if "login_throttle" in settings.CACHES:
        try:
            return caches["login_throttle"]
        except Exception:
            pass
    return _WEB_LOGIN_FALLBACK_CACHE


def _user_exists_for_login_id(login_id: str) -> bool:
    """Return True when a user matches ``login_id`` case-insensitively."""
    try:
        from django.contrib.auth import get_user_model

        user_model = get_user_model()
        lookup = {f"{user_model.USERNAME_FIELD}__iexact": login_id}
        return user_model.objects.filter(**lookup).exists()
    except Exception:
        return False


def _web_login_ip_key(request) -> str | None:
    """Throttle bucket for a web-login attempt (DEF-009).

    Failures targeting a *known* account are bucketed per IP+account
    (mirroring the API login throttle in ``accounts/api.py``), so a noisy
    neighbour on the same NAT/IP cannot lock out a valid user. Attempts
    naming an unknown/invalid identifier keep the legacy pure-IP bucket:
    that spray/stuffing pattern (many invented identifiers from one IP)
    still trips the IP-level cap exactly as before.
    """
    ip = client_ip(request) or request.META.get("REMOTE_ADDR")
    if not ip:
        return None
    login_id = axes_username(request)
    if login_id and _user_exists_for_login_id(login_id):
        return f"web_login_ip_user:{ip}:{login_id}"
    return f"web_login_ip:{ip}"


def _clear_web_login_user_failure(request, user) -> None:
    """Reset the per-IP+account web-login counter after a successful login."""
    if user is None or not _web_login_throttle_enabled():
        return
    ip = client_ip(request) or request.META.get("REMOTE_ADDR")
    login_id = (getattr(user, "get_username", lambda: "")() or "").strip().lower()
    if not ip or not login_id:
        return
    # Skip cache DELETE when dispatch already verified no failure bucket existed for this user.
    if getattr(request, "_web_login_user_failure_present", None) is False and (axes_username(request) or "") == login_id:
        return
    try:
        _web_login_ip_cache().delete(f"web_login_ip_user:{ip}:{login_id}")
    except Exception:
        pass


def _web_login_ip_limits() -> tuple[int, int]:
    limit = int(getattr(settings, "WEB_LOGIN_IP_FAILURE_LIMIT", 20))
    window = int(getattr(settings, "WEB_LOGIN_IP_WINDOW_SECONDS", 300))
    return max(1, limit), max(1, window)


def _web_login_throttle_enabled() -> bool:
    return bool(getattr(settings, "RATE_LIMITING_ENABLED", True) and getattr(settings, "AXES_ENABLED", True))


def _render_web_login_lockout(request):
    limit, window = _web_login_ip_limits()
    template_name = getattr(settings, "AXES_LOCKOUT_TEMPLATE", "accounts/locked.html")
    return render(
        request,
        template_name,
        {"failure_limit": limit, "cooloff_timedelta": timedelta(seconds=window)},
        status=429,
    )


def _is_web_login_ip_blocked(request) -> bool:
    if not _web_login_throttle_enabled():
        return False
    ip = client_ip(request) or request.META.get("REMOTE_ADDR")
    if not ip:
        return False
    limit, _ = _web_login_ip_limits()
    backend = _web_login_ip_cache()
    ip_key = f"web_login_ip:{ip}"
    login_id = axes_username(request)
    try:
        if not login_id:
            count = backend.get(ip_key) or 0
            return int(count) >= limit
        user_key = f"web_login_ip_user:{ip}:{login_id}"
        counts = backend.get_many([user_key, ip_key])
        user_count = counts.get(user_key)
        if user_count is not None:
            request._web_login_user_failure_present = True
            return int(user_count) >= limit
        request._web_login_user_failure_present = False
        ip_count = counts.get(ip_key)
        if ip_count is None or int(ip_count) < limit:
            return False
        # IP spray bucket reached limit: query DB only now to exempt valid accounts on shared NAT.
        return not _user_exists_for_login_id(login_id)
    except Exception:
        return False


def _record_web_login_ip_failure(request) -> bool:
    if not _web_login_throttle_enabled():
        return False
    key = _web_login_ip_key(request)
    if not key:
        return False
    limit, window = _web_login_ip_limits()
    backend = _web_login_ip_cache()
    try:
        if backend.add(key, 1, timeout=window):
            count = 1
        else:
            try:
                count = backend.incr(key)
            except ValueError:
                backend.set(key, 1, timeout=window)
                count = 1
        return int(count) >= limit
    except Exception:
        return False


@method_decorator(ensure_csrf_cookie, name="dispatch")
@method_decorator(never_cache, name="dispatch")
class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = EmailAuthenticationForm
    redirect_authenticated_user = True

    def dispatch(self, request, *args, **kwargs):
        if request.method == "POST" and _is_web_login_ip_blocked(request):
            return _render_web_login_lockout(request)
        if request.method == "GET" and (request.GET.get("logout") or request.GET.get("logged_out")):
            if request.user.is_authenticated:
                from django.contrib.auth import logout as auth_logout
                auth_logout(request)
            rotate_token(request)
            if request.GET.get("timeout"):
                from django.contrib import messages
                messages.info(request, "Your session has expired due to 5 minutes of inactivity. Please sign in again.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        raw_next = ctx.get("next") or self.request.GET.get(self.redirect_field_name, "")
        ctx["next"] = raw_next if _is_safe_next_url(self.request, raw_next) else ""
        return ctx

    def form_invalid(self, form):
        response = super().form_invalid(form)
        if _record_web_login_ip_failure(self.request):
            return _render_web_login_lockout(self.request)
        return response

    def form_valid(self, form):
        user = form.get_user()
        if user:
            services.activate_pending_memberships(user, request=self.request)
        _clear_web_login_user_failure(self.request, user)
        # When no persisted anonymous session exists yet, defer session creation to SessionMiddleware
        # so auth_login's cycle_key() + form_valid session keys write django_session once instead of twice.
        sess = self.request.session
        defer_create = getattr(sess, "session_key", None) is None
        if defer_create:
            sess.cycle_key = lambda: None
        try:
            response = super().form_valid(form)
        finally:
            if defer_create:
                sess.__dict__.pop("cycle_key", None)
        self.request.session["_last_activity_ts"] = int(time.time())
        # Remember me cookie persistence: 0 = browser session cookie when unticked
        if not self.request.POST.get("remember"):
            self.request.session.set_expiry(0)
        else:
            self.request.session.set_expiry(settings.SESSION_COOKIE_AGE)
        if user:
            try:
                from apps.tenancy import selectors
                memberships = selectors.cached_active_memberships(user)
                if memberships and (selectors.SESSION_KEY not in self.request.session or not self.request.session[selectors.SESSION_KEY]):
                    self.request.session[selectors.SESSION_KEY] = str(memberships[0].organization_id)
            except Exception:
                pass
        return response

    def get_success_url(self):
        redirect_to = self.get_redirect_url()
        user = self.request.user
        is_platform = bool(getattr(user, "is_platform_admin", False) or getattr(user, "is_superuser", False))

        # Security & routing boundary: Non-platform users must NEVER be routed to /platform/*
        if redirect_to and redirect_to.startswith("/platform/") and not is_platform:
            redirect_to = None

        if redirect_to and (redirect_to == "/app/portal" or redirect_to.startswith("/app/portal/")) and is_platform:
            redirect_to = None

        is_default_dest = (
            not redirect_to
            or redirect_to in ("/", "/accounts/login/", "/accounts/logout/")
            or redirect_to.startswith("/accounts/")
            or redirect_to == "/app"
        )

        if not is_platform:
            from apps.tenancy import selectors
            from apps.ui.utils import is_client_membership

            org_id = self.request.session.get(selectors.SESSION_KEY)
            memberships = selectors.cached_active_memberships(user)
            membership = None
            if org_id:
                membership = next((m for m in memberships if str(m.organization_id) == str(org_id)), None)
            if membership is None and len(memberships) == 1:
                membership = memberships[0]

            if membership is not None and is_client_membership(membership):
                is_portal_target = redirect_to == "/app/portal" or redirect_to.startswith("/app/portal/") if redirect_to else False
                if is_default_dest or (not is_portal_target and redirect_to.startswith("/app/")):
                    return "/app/portal/"

        # Ignore empty, root (/), or auth loop destinations; standard login always lands at /app/
        if is_default_dest:
            return reverse("ui:home")

        return redirect_to


class LogoutView(auth_views.LogoutView):
    """POST-only logout view with AJAX/Fetch API support, audit logging, and full cookie deletion."""

    http_method_names = ["post", "options"]
    next_page = "/"

    def post(self, request, *args, **kwargs):
        is_ajax = (
            request.headers.get("x-requested-with") == "XMLHttpRequest"
            or "application/json" in request.headers.get("accept", "")
        )
        if is_ajax:
            from django.contrib.auth import logout as auth_logout
            from django.http import JsonResponse
            auth_logout(request)
            rotate_token(request)
            response = JsonResponse({"status": "logged_out", "redirect_url": "/"})
        else:
            response = super().post(request, *args, **kwargs)
            rotate_token(request)

        response.delete_cookie(
            settings.SESSION_COOKIE_NAME,
            domain=settings.SESSION_COOKIE_DOMAIN,
            path=settings.SESSION_COOKIE_PATH or "/",
        )
        for cookie_name in request.COOKIES:
            if cookie_name == settings.CSRF_COOKIE_NAME:
                continue
            response.delete_cookie(
                cookie_name,
                domain=settings.SESSION_COOKIE_DOMAIN,
                path=settings.SESSION_COOKIE_PATH or "/",
            )
        response["Clear-Site-Data"] = '"cache"'
        response["Cache-Control"] = "no-cache, no-store, must-revalidate, max-age=0, private"
        response["Pragma"] = "no-cache"
        response["Expires"] = "0"
        return response


class ActivateView(auth_views.PasswordResetConfirmView):
    """Invitation link: the invited user chooses a password; pending memberships become ACTIVE."""

    template_name = "accounts/activate.html"
    success_url = reverse_lazy("accounts:login")

    def form_valid(self, form):
        response = super().form_valid(form)
        services.activate_pending_memberships(form.user, request=self.request)
        audit.record("auth.password_set", actor=form.user, target=form.user, target_repr=form.user.email,
                     request=self.request)
        messages.success(self.request, "Your password is set. Sign in to continue.")
        return response


class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "accounts/email/password_reset.txt"
    subject_template_name = "accounts/email/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    form_class = StyledSetPasswordForm
    success_url = reverse_lazy("accounts:login")

    def form_valid(self, form):
        response = super().form_valid(form)
        from .jwt_revocation import revoke_all_user_credentials

        revoke_all_user_credentials(form.user, clear_sessions=True)
        services.activate_pending_memberships(form.user, request=self.request)
        audit.record("auth.password_reset", actor=form.user, target=form.user, target_repr=form.user.email,
                     request=self.request)
        messages.success(self.request, "Password updated. Sign in with your new password.")
        return response


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    form_class = StyledPasswordChangeForm
    success_url = reverse_lazy("accounts:profile")

    def form_valid(self, form):
        response = super().form_valid(form)
        from .jwt_revocation import revoke_all_user_credentials

        revoke_all_user_credentials(self.request.user, clear_sessions=False)
        audit.record("auth.password_changed", actor=self.request.user, target=self.request.user,
                     target_repr=self.request.user.email, request=self.request)
        messages.success(self.request, "Password changed.")
        return response


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        before = {"full_name": request.user.full_name, "phone": request.user.phone}
        form.save()
        audit.record("user.profile_updated", actor=request.user, target=request.user,
                     target_repr=request.user.email, before=before,
                     after={"full_name": form.instance.full_name, "phone": form.instance.phone},
                     request=request)
        messages.success(request, "Profile updated.")
        return redirect("accounts:profile")
    return render(request, "accounts/profile.html", {"form": form})
