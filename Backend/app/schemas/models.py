"""Request models for authentication, workspace, link, and sharing routes.

These shapes keep incoming data consistent before route logic uses it.
"""

from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Email(BaseModel):
    email: str


class Signup(Email):
    full_name: str
    company_name: str
    # 72 is bcrypt's limit: longer passwords would be silently cut.
    password: str = Field(min_length=12, max_length=72)


class Login(Email):
    # Cap the length so huge inputs cannot slow the hashing.
    password: str = Field(max_length=72)


class Otp(Email):
    code: str


class ResetPassword(BaseModel):
    token: str  # the long token from the email link
    new_password: str = Field(min_length=12, max_length=72)


class WorkspaceMemberInput(BaseModel):
    email: str
    # Admin is not allowed here: admins only come from signup.
    role: Literal["coordinator", "member", "viewer"]


class WorkspaceCreate(BaseModel):
    name: str
    description: str = ""
    members: list[WorkspaceMemberInput] = Field(default_factory=list)


class WorkspaceMemberRole(BaseModel):
    role: Literal["coordinator", "member", "viewer"]


class LinkCreate(BaseModel):
    destination: str
    workspace_id: UUID
    title: str = ""
    # AC5: optional custom short code.
    alias: str | None = None


class LinkUpdate(BaseModel):
    destination: str | None = None
    title: str | None = None
    # Coordinators can hand a link to someone else.
    owner_id: UUID | None = None


class ShareCreate(BaseModel):
    email: str
    # None means no end date; the route accepts only 7, 30 or None.
    days: int | None = 30


class InviteCreate(BaseModel):
    email: str
    full_name: str
    role: Literal["coordinator", "member", "viewer"]
    # AC3: how long the invite link works: 24 h, 48 h or 7 days.
    expires_hours: Literal[24, 48, 168] = 24


class InviteAccept(BaseModel):
    password: str = Field(min_length=12, max_length=72)


class ReportCreate(BaseModel):
    workspace_id: UUID
    date_from: date
    date_to: date
    # Only these two file types can be built.
    file_format: Literal["pdf", "csv"]
