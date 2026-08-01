from datetime import timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from atlas.db.base import utcnow
from atlas.models import LoginAttempt


class RateLimitService:
    window = timedelta(minutes=1)

    def __init__(self, limit: int) -> None:
        self.limit = limit

    def status(self, session: Session, key: str) -> tuple[bool, int]:
        cutoff = utcnow() - self.window
        session.execute(delete(LoginAttempt).where(LoginAttempt.attempted_at < cutoff))
        count = int(
            session.scalar(
                select(func.count())
                .select_from(LoginAttempt)
                .where(LoginAttempt.key == key, LoginAttempt.attempted_at >= cutoff)
            )
            or 0
        )
        return count >= self.limit, max(0, self.limit - count)

    def register_failure(self, session: Session, key: str) -> None:
        session.add(LoginAttempt(key=key))

    def clear(self, session: Session, key: str) -> None:
        session.execute(delete(LoginAttempt).where(LoginAttempt.key == key))
