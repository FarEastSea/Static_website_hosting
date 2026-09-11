from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SLUG_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{1,62})[a-z0-9]$")


class FromOrm(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class SetupRequest(BaseModel):
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=100)
    password: str


class LoginRequest(BaseModel):
    username: str
    password: str


class UserCreate(SetupRequest):
    role: Literal["admin", "editor"] = "editor"


class UserUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    role: Literal["admin", "editor"] | None = None
    is_active: bool | None = None


class PasswordUpdate(BaseModel):
    password: str


class UserRead(FromOrm):
    id: int
    username: str
    display_name: str
    role: str
    is_active: bool
    created_at: datetime
    last_login_at: datetime | None


class SessionRead(FromOrm):
    id: int
    user_agent: str | None
    ip_address: str | None
    created_at: datetime
    last_seen_at: datetime
    expires_at: datetime


class SiteCreate(BaseModel):
    slug: str
    name: str = Field(min_length=1, max_length=120)
    description: str = ""
    entry_file: str = "index.html"
    not_found_mode: Literal["404", "spa"] = "404"
    is_active: bool = True

    @field_validator("slug")
    @classmethod
    def valid_slug(cls, value: str) -> str:
        value = value.strip().lower()
        if not SLUG_PATTERN.fullmatch(value):
            raise ValueError("slug 需为 3-64 位小写字母、数字或连字符")
        return value

    @field_validator("entry_file")
    @classmethod
    def valid_entry(cls, value: str) -> str:
        value = value.replace("\\", "/").lstrip("/")
        if not value or ".." in value.split("/"):
            raise ValueError("入口文件路径无效")
        return value


class SiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = None
    entry_file: str | None = None
    not_found_mode: Literal["404", "spa"] | None = None
    is_active: bool | None = None


class ReleaseSummary(FromOrm):
    """版本列表用的精简视图，不含可能包含数千条记录的 manifest。"""

    id: int
    site_id: int
    version: int
    rel_path: str
    file_count: int
    total_size: int
    checksum: str
    description: str
    created_by: int | None
    created_at: datetime


class ReleaseRead(ReleaseSummary):
    manifest_json: list[dict[str, Any]]


class SiteRead(FromOrm):
    id: int
    slug: str
    name: str
    description: str
    entry_file: str
    not_found_mode: str
    is_active: bool
    status: str
    active_release_id: int | None
    total_size: int = 0
    created_at: datetime
    updated_at: datetime


class AuditRead(FromOrm):
    id: int
    actor_id: int | None
    actor_name: str
    action: str
    resource_type: str
    resource_id: str | None
    result: str
    ip_address: str | None
    request_id: str | None
    details_json: dict[str, Any]
    created_at: datetime


class RecycleRead(FromOrm):
    id: int
    kind: str
    slug: str
    size_bytes: int
    deleted_at: datetime
    purge_after: datetime


class Page(BaseModel):
    items: list[Any]
    total: int
    page: int
    page_size: int


class OverviewRead(BaseModel):
    """概览页所需的全部聚合数据，避免前端逐站点拉取版本列表。"""

    site_count: int
    active_site_count: int
    release_count: int
    total_size: int
    recent_release_dates: list[datetime]
    recent_audit: list[AuditRead]
