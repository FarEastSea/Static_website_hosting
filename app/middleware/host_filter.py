"""Host-based request filtering middleware.

Provides three-way enforcement for domain isolation:

* **Admin domain** — full management API and admin UI. Any ``/sites/``
  request is **redirected** to the sites domain so uploaded site scripts
  never execute under the admin origin.
* **Sites domain** — only site content and the public runtime/health
  endpoints are served; all management routes return 404.
* **Unknown / no config** — all paths pass through (dev-mode fallback).
"""

from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.status import HTTP_404_NOT_FOUND

from app import config


def _hostname(value: str) -> str:
    """Normalize a Host or X-Forwarded-Host value for matching."""
    value = value.split(",", 1)[0].strip().lower()
    if value.startswith("["):
        return value[1:value.find("]")] if "]" in value else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def _match_host(host: str, patterns: list[str]) -> bool:
    """Check if host matches any pattern in the list.

    Supports exact match and wildcard prefix match (e.g. ``.example.com``).
    """
    host = _hostname(host)
    for pattern in patterns:
        p = _hostname(pattern)
        if p.startswith("."):
            # Wildcard: .example.com matches admin.example.com
            if host.endswith(p) or host == p.lstrip("."):
                return True
        elif host == p:
            return True
    return False


def _is_admin_host(host: str) -> bool:
    if not config.SSM_ADMIN_HOSTS:
        return True  # no restriction configured = allow all
    return _match_host(host, config.SSM_ADMIN_HOSTS)


def _is_sites_host(host: str) -> bool:
    if not config.SSM_SITES_HOSTS:
        return False
    return _match_host(host, config.SSM_SITES_HOSTS)


def _pick_sites_host(host: str) -> str | None:
    """Pick a concrete sites hostname for redirect targets.

    Priority:
    1. First non-wildcard entry from ``SSM_SITES_HOSTS`` (e.g. ``sites.example.com``)
    2. Derive from the current host by replacing ``admin.`` → ``sites.``
    3. ``None`` if neither is available — skip the redirect.
    """
    for h in config.SSM_SITES_HOSTS:
        if not h.startswith("."):
            h_clean = h.strip().lower()
            if h_clean:
                return h_clean
    host_lower = _hostname(host)
    if host_lower.startswith("admin."):
        return "sites." + host_lower.removeprefix("admin.")
    return None


# Paths allowed on the sites domain
_SITES_ALLOWED_PREFIXES = (
    "/sites/",
    "/api/runtime/",
    "/api/health/",
)

# Paths explicitly denied on the sites domain
_SITES_DENIED_PREFIXES = (
    "/api/sites",
    "/api/users",
    "/api/auth",
    "/admin",
    "/docs",
    "/redoc",
    "/openapi.json",
)


class HostFilterMiddleware(BaseHTTPMiddleware):
    """Restrict route access based on the request ``Host`` header.

    Three-way enforcement:

    * **Admin domain** — full management API and admin UI. Any ``/sites/``
      request is **redirected** to the sites domain so uploaded site scripts
      never execute under the admin origin.
    * **Sites domain** — only site content and the public runtime/health
      endpoints. All management routes return 404.
    * **Unknown / no config** — everything passes through (dev-mode fallback).
    """

    async def dispatch(
        self,
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        from fastapi.responses import PlainTextResponse, RedirectResponse

        host = request.headers.get("x-forwarded-host", "") or request.headers.get("host", "")

        # ── Site domain: restrict to site-serving paths only ──────────────
        if _is_sites_host(host) and not _is_admin_host(host):
            path = request.url.path
            for prefix in _SITES_DENIED_PREFIXES:
                if path.startswith(prefix):
                    return PlainTextResponse("Not Found", status_code=HTTP_404_NOT_FOUND)
            allowed = any(path.startswith(p) for p in _SITES_ALLOWED_PREFIXES)
            if not allowed:
                return PlainTextResponse("Not Found", status_code=HTTP_404_NOT_FOUND)

        # ── Admin domain: redirect site visits to the sites domain ────────
        # Only redirect when admin hosts are explicitly configured (production)
        # and the request host is NOT also a sites host (avoids redirect loops
        # when both domains use the same wildcard pattern like ``.example.com``).
        # In dev mode (SSM_ADMIN_HOSTS is empty) the middleware lets everything through.
        if config.SSM_ADMIN_HOSTS and _is_admin_host(host) and not _is_sites_host(host):
            path = request.url.path
            if path.startswith("/sites/"):
                sites_host = _pick_sites_host(host)
                if sites_host:
                    scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
                    redirect_url = f"{scheme}://{sites_host}{path}"
                    if request.url.query:
                        redirect_url += "?" + request.url.query
                    return RedirectResponse(url=redirect_url, status_code=302)

        return await call_next(request)
