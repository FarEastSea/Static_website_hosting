from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
from dataclasses import dataclass

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError

PASSWORD_MIN_LENGTH = 10
ARGON2ID = "argon2id"
PBKDF2 = "pbkdf2_sha256:120000"


class PasswordPolicyError(ValueError):
    pass


class PasswordService:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()

    @staticmethod
    def validate(password: str) -> None:
        if len(password) < PASSWORD_MIN_LENGTH:
            raise PasswordPolicyError(f"密码至少需要 {PASSWORD_MIN_LENGTH} 位")

    def hash(self, password: str) -> str:
        self.validate(password)
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str, algorithm: str) -> bool:
        if algorithm == ARGON2ID:
            try:
                return self._hasher.verify(password_hash, password)
            except (VerifyMismatchError, InvalidHashError):
                return False
        if algorithm == PBKDF2:
            try:
                salt, encoded_hash = password_hash.split("$", 1)
                digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt.encode(), 120_000)
                candidate = base64.urlsafe_b64encode(digest).decode("ascii")
                return hmac.compare_digest(candidate, encoded_hash)
            except ValueError:
                return False
        return False

    def needs_rehash(self, password_hash: str, algorithm: str) -> bool:
        return algorithm != ARGON2ID or self._hasher.check_needs_rehash(password_hash)


@dataclass(frozen=True)
class SessionToken:
    plain: str
    digest: str


def create_session_token() -> SessionToken:
    plain = secrets.token_urlsafe(48)
    return SessionToken(plain=plain, digest=hash_token(plain))


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
