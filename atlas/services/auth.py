from __future__ import annotations

from datetime import timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session as DbSession

from atlas.core.security import ARGON2ID, PasswordService, create_session_token, hash_token
from atlas.db.base import utcnow
from atlas.models import Session, User
from atlas.repositories.users import UserRepository


class AuthService:
    def __init__(self, passwords: PasswordService, session_hours: int) -> None:
        self.passwords = passwords
        self.session_hours = session_hours

    def authenticate(self, db: DbSession, username: str, password: str) -> User | None:
        user = UserRepository(db).by_username(username)
        if not user or not user.is_active:
            return None
        if not self.passwords.verify(password, user.password_hash, user.password_algo):
            return None
        if self.passwords.needs_rehash(user.password_hash, user.password_algo):
            user.password_hash = self.passwords.hash(password)
            user.password_algo = ARGON2ID
        user.last_login_at = utcnow()
        return user

    def create_session(
        self, db: DbSession, user: User, user_agent: str | None, ip_address: str | None
    ) -> tuple[str, Session]:
        token = create_session_token()
        session = Session(
            user_id=user.id,
            token_hash=token.digest,
            user_agent=user_agent,
            ip_address=ip_address,
            expires_at=utcnow() + timedelta(hours=self.session_hours),
        )
        db.add(session)
        db.flush()
        return token.plain, session

    def resolve_session(
        self, db: DbSession, plain_token: str | None
    ) -> tuple[User, Session] | None:
        if not plain_token:
            return None
        now = utcnow()
        session = db.scalar(
            select(Session).where(
                Session.token_hash == hash_token(plain_token),
                Session.revoked_at.is_(None),
                Session.expires_at > now,
            )
        )
        if not session:
            return None
        user = db.get(User, session.user_id)
        if not user or not user.is_active:
            return None
        session.last_seen_at = now
        return user, session

    def revoke(self, db: DbSession, session_id: int, user_id: int) -> bool:
        current = db.scalar(
            select(Session).where(Session.id == session_id, Session.user_id == user_id)
        )
        if not current:
            return False
        current.revoked_at = utcnow()
        return True

    def revoke_all(self, db: DbSession, user_id: int) -> int:
        ids = list(
            db.scalars(
                select(Session.id).where(Session.user_id == user_id, Session.revoked_at.is_(None))
            )
        )
        db.execute(
            update(Session)
            .where(Session.user_id == user_id, Session.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        return len(ids)

    def cleanup_expired(self, db: DbSession) -> None:
        db.execute(delete(Session).where(Session.expires_at < utcnow()))
