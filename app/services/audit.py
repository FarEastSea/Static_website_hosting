"""Audit logging service.

Records administrative actions for security review and troubleshooting.
"""

import logging
from dataclasses import dataclass, asdict

from app.database import db_session

logger = logging.getLogger("ssm.audit")


@dataclass
class AuditEntry:
    actor: str
    action: str
    resource_type: str
    resource_id: str | None = None
    result: str = "ok"
    ip_address: str | None = None
    request_id: str | None = None
    details: str | None = None


def log(entry: AuditEntry) -> None:
    """Persist an audit log entry to the database."""
    try:
        with db_session() as db:
            db.execute(
                """
                INSERT INTO audit_logs
                    (actor, action, resource_type, resource_id, result,
                     ip_address, request_id, details)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    entry.actor,
                    entry.action,
                    entry.resource_type,
                    entry.resource_id,
                    entry.result,
                    entry.ip_address,
                    entry.request_id,
                    entry.details,
                ),
            )
        logger.info("AUDIT: %s %s %s -> %s", entry.actor, entry.action, entry.resource_id, entry.result)
    except Exception:
        logger.exception("Failed to write audit log for %s %s", entry.actor, entry.action)
