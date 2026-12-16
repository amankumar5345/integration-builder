"""Unified user schema.

Every generated connector, whatever the source app, must turn its records into
this one shape. This is what lets CloudEagle compare usage across hundreds of
apps and spot unused licenses.
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

Status = Literal["active", "inactive", "invited", "suspended", "deprovisioned", "unknown"]


class UnifiedUser(BaseModel):
    external_id: str = Field(min_length=1, description="The user's ID in the source app")
    email: Optional[str] = Field(default=None, description="Primary email, lowercased")
    name: Optional[str] = None
    role: Optional[str] = Field(default=None, description="Role in the source app, e.g. admin, member")
    status: Status = "unknown"
    created_at: Optional[datetime] = None
    last_active_at: Optional[datetime] = Field(default=None, description="Most recent known activity")
    license_type: Optional[str] = None
    usage_events_30d: Optional[int] = Field(default=None, ge=0, description="Activity count in last 30 days")
    source_app: str = Field(min_length=1)

    @field_validator("email")
    @classmethod
    def _email(cls, v: Optional[str]) -> Optional[str]:
        if v is None or v == "":
            return None
        v = v.strip().lower()
        if not EMAIL_RE.match(v):
            raise ValueError(f"not a valid email: {v!r}")
        return v


UNIFIED_FIELDS_DOC = """UnifiedUser fields:
- external_id (str, required): the user's ID in the source app
- email (str | None): primary email
- name (str | None)
- role (str | None): role in the source app, e.g. "admin", "member", "owner"
- status: one of "active", "inactive", "invited", "suspended", "deprovisioned", "unknown"
- created_at (ISO-8601 datetime string | None)
- last_active_at (ISO-8601 datetime string | None): most recent known activity
- license_type (str | None)
- usage_events_30d (int >= 0 | None): number of activity events in the last 30 days
- source_app (str, required)"""
