from __future__ import annotations

from typing import Any

from fastapi import Request
from sqlalchemy.orm import Session

from atlas.models import AuditLog, User


class AuditService:
    def record(
        self,
        session: Session,
        *,
        request: Request | None,
        actor: User | None,
        action: str,
        resource_type: str,
        resource_id: str | int | None = None,
        result: str = "success",
        details: dict[str, Any] | None = None,
    ) -> AuditLog:
        log = AuditLog(
            actor_id=actor.id if actor else None,
            actor_name=actor.username if actor else "system",
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            result=result,
            ip_address=request.client.host if request and request.client else None,
            request_id=getattr(request.state, "request_id", None) if request else None,
            details_json=details or {},
        )
        session.add(log)
        return log
