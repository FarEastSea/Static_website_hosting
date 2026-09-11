from __future__ import annotations

import logging
import os
from functools import cached_property
from pathlib import Path
from typing import Annotated, Any

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

logger = logging.getLogger("atlas.config")

LEGACY_NAMES = {
    "ENV": "ENV",
    "DATA_DIR": "DATA_DIR",
    "ADMIN_HOSTS": "ADMIN_HOSTS",
    "SITES_HOSTS": "SITES_HOSTS",
    "FORCE_SECURE_COOKIES": "FORCE_SECURE_COOKIES",
    "MAX_UPLOAD_BYTES": "MAX_UPLOAD_BYTES",
    "MAX_UNZIPPED_BYTES": "MAX_UNZIPPED_BYTES",
    "MAX_FILES_PER_SITE": "MAX_FILES_PER_SITE",
    "MAX_RELEASES_PER_SITE": "MAX_RELEASES_PER_SITE",
    "LOGIN_RATE_LIMIT": "LOGIN_RATE_LIMIT",
    "RECYCLE_BIN_RETENTION_DAYS": "RECYCLE_RETENTION_DAYS",
    "LOG_LEVEL": "LOG_LEVEL",
    "ADMIN_USERNAME": "BOOTSTRAP_USERNAME",
    "ADMIN_PASSWORD": "BOOTSTRAP_PASSWORD",
}


def _legacy_environment() -> dict[str, Any]:
    values: dict[str, Any] = {}
    for old_suffix, new_suffix in LEGACY_NAMES.items():
        old_name = f"SSM_{old_suffix}"
        new_name = f"ATLAS_{new_suffix}"
        if old_name in os.environ and new_name not in os.environ:
            values[new_suffix.lower()] = os.environ[old_name]
            logger.warning("%s 已弃用，请改用 %s", old_name, new_name)
    if "SSM_SESSION_SECRET" in os.environ:
        logger.warning("SSM_SESSION_SECRET 已弃用且不再使用；升级后现有会话会失效")
    if "data_dir" not in values and "ATLAS_DATA_DIR" not in os.environ:
        legacy_database = os.environ.get("SSM_DB_PATH")
        legacy_sites = os.environ.get("SSM_SITES_DIR")
        if legacy_database:
            values["data_dir"] = str(Path(legacy_database).expanduser().parent)
            logger.warning("SSM_DB_PATH 已弃用；v2 已从其父目录推导 ATLAS_DATA_DIR")
        elif legacy_sites:
            values["data_dir"] = str(Path(legacy_sites).expanduser().parent)
            logger.warning("SSM_SITES_DIR 已弃用；v2 已从其父目录推导 ATLAS_DATA_DIR")
    return values


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ATLAS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    env: str = "development"
    data_dir: Path = Path("data")
    admin_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    sites_hosts: Annotated[list[str], NoDecode] = Field(default_factory=list)
    trust_forwarded_host: bool = False
    force_secure_cookies: bool = False
    max_upload_bytes: int = 50 * 1024 * 1024
    max_unzipped_bytes: int = 200 * 1024 * 1024
    max_files_per_site: int = 5000
    max_releases_per_site: int = 20
    login_rate_limit: int = 5
    recycle_retention_days: int = 7
    auto_migrate: bool = True
    log_level: str = "INFO"
    bootstrap_username: str | None = None
    bootstrap_password: str | None = None
    session_hours: int = 8
    lock_stale_seconds: int = 300

    @field_validator("admin_hosts", "sites_hosts", mode="before")
    @classmethod
    def parse_hosts(cls, value: Any) -> Any:
        if isinstance(value, str):
            return [item.strip().lower() for item in value.split(",") if item.strip()]
        return value

    @field_validator("data_dir", mode="after")
    @classmethod
    def resolve_data_dir(cls, value: Path) -> Path:
        return value.expanduser().resolve()

    @model_validator(mode="after")
    def validate_limits(self) -> Settings:
        positive = (
            "max_upload_bytes",
            "max_unzipped_bytes",
            "max_files_per_site",
            "max_releases_per_site",
            "login_rate_limit",
            "recycle_retention_days",
            "session_hours",
            "lock_stale_seconds",
        )
        if any(getattr(self, name) <= 0 for name in positive):
            raise ValueError("容量、数量和保留期配置必须为正整数")
        if self.env.lower() == "production":
            if not self.trust_forwarded_host:
                logger.warning("未信任转发头；请确认代理已通过可信连接传递 HTTPS 协议信息")
            if not self.admin_hosts or not self.sites_hosts:
                raise ValueError("生产环境必须配置 ATLAS_ADMIN_HOSTS 与 ATLAS_SITES_HOSTS")
            if set(self.admin_hosts) & set(self.sites_hosts):
                raise ValueError("管理域名与站点域名必须隔离")
            if self.bootstrap_password in {"admin", "admin123", "password", "changeme"}:
                raise ValueError("生产环境禁止使用默认初始化凭据")
        return self

    @cached_property
    def database_path(self) -> Path:
        return self.data_dir / "atlas.db"

    @cached_property
    def storage_dir(self) -> Path:
        return self.data_dir / "storage"

    @cached_property
    def sites_dir(self) -> Path:
        return self.storage_dir / "sites"

    @cached_property
    def recycle_dir(self) -> Path:
        return self.storage_dir / "recycle"

    @cached_property
    def tmp_dir(self) -> Path:
        return self.storage_dir / "tmp"

    @cached_property
    def locks_dir(self) -> Path:
        return self.data_dir / "locks"

    def ensure_directories(self) -> None:
        for path in (self.data_dir, self.sites_dir, self.recycle_dir, self.tmp_dir, self.locks_dir):
            path.mkdir(parents=True, exist_ok=True)


def get_settings(**overrides: Any) -> Settings:
    legacy = _legacy_environment()
    legacy.update(overrides)
    return Settings(**legacy)
