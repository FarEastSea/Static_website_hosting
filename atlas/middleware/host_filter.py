from __future__ import annotations

from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import PlainTextResponse, RedirectResponse, Response

from atlas.core.config import Settings

SITE_ALLOWED = ("/sites/", "/api/runtime/", "/api/v1/health/")


def hostname(value: str) -> str:
    value = value.split(",", 1)[0].strip().lower()
    if value.startswith("["):
        return value[1 : value.find("]")] if "]" in value else value
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def matches(host: str, patterns: list[str]) -> bool:
    host = hostname(host)
    for pattern in patterns:
        normalized = hostname(pattern)
        if normalized.startswith(".") and (host.endswith(normalized) or host == normalized[1:]):
            return True
        if host == normalized:
            return True
    return False


class HostFilterMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: object, settings: Settings) -> None:
        super().__init__(app)  # type: ignore[arg-type]
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        raw_host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        is_admin = (
            matches(raw_host, self.settings.admin_hosts) if self.settings.admin_hosts else True
        )
        is_sites = (
            matches(raw_host, self.settings.sites_hosts) if self.settings.sites_hosts else False
        )
        path = request.url.path
        if (
            is_sites
            and not is_admin
            and not any(path.startswith(prefix) for prefix in SITE_ALLOWED)
        ):
            return PlainTextResponse("Not Found", status_code=404)
        if self.settings.admin_hosts and is_admin and not is_sites and path.startswith("/sites/"):
            concrete = next(
                (host for host in self.settings.sites_hosts if not host.startswith(".")), None
            )
            if concrete:
                scheme = request.headers.get("x-forwarded-proto", request.url.scheme)
                location = f"{scheme}://{concrete}{path}"
                if request.url.query:
                    location += f"?{request.url.query}"
                return RedirectResponse(location, status_code=302)
        return await call_next(request)
