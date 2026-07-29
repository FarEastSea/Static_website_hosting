"""Security headers middleware.

Applies security-related HTTP headers to all responses.
Different policies are applied for admin vs sites domains.
"""

from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

from app.middleware.host_filter import _is_admin_host


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Add security-related HTTP headers to responses."""

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        response = await call_next(request)

        # Universal security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-Frame-Options"] = "DENY"

        host = request.headers.get("x-forwarded-host", "") or request.headers.get("host", "")

        if _is_admin_host(host):
            # Stricter CSP for admin domain
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; "
                "script-src 'self'; "
                "style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; "
                "connect-src 'self'; "
                "frame-ancestors 'none'; "
                "form-action 'self'"
            )
        else:
            # Permissive CSP for sites domain (uploaded content may need various resources)
            response.headers["Content-Security-Policy"] = (
                "frame-ancestors 'none'; "
                "sandbox allow-scripts allow-same-origin allow-forms"
            )

        return response
