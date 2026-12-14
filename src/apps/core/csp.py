"""Content-Security-Policy (audit finding S-1). A fresh nonce per request is exposed as ``request.csp_nonce`` and,
through ``apps.core.csp.csp_nonce``, as ``{{ csp_nonce }}`` for inline ``<script>`` blocks (including
self-hosted API docs). Inline event handler attributes are forbidden; inline ``style`` attributes are
tolerated (``style-src 'unsafe-inline'``) because they cannot execute script."""
import secrets

POLICY = (
    "default-src 'self'; script-src 'self' 'nonce-{nonce}'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "img-src 'self' data:; font-src 'self' data: https://fonts.gstatic.com; connect-src 'self'; object-src 'none'; base-uri 'self'; "
    "form-action 'self'; frame-ancestors 'none'"
)


class ContentSecurityPolicyMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.csp_nonce = secrets.token_urlsafe(16)
        response = self.get_response(request)
        if "Content-Security-Policy" not in response:
            response["Content-Security-Policy"] = POLICY.format(nonce=request.csp_nonce)
        # the M12 scanner needs the camera on our own pages only (never in embedded third-party content)
        response.setdefault("Permissions-Policy", "camera=(self), microphone=(), geolocation=()")
        return response


def csp_nonce(request):
    return {"csp_nonce": getattr(request, "csp_nonce", "")}
