"""Request models for authentication, workspace, link, and sharing routes.

These shapes keep incoming data consistent before route logic uses it.
"""

from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class Email(BaseModel):
    email: str


class Signup(Email):
    full_name: str
    company_name: str
    password: str = Field(min_length=12, max_length=72)


class Login(Email):
    password: str = Field(max_length=72)


class Otp(Email):
    code: str


class ResetPassword(BaseModel):
    token: str  # the long token from the email link
    new_password: str = Field(min_length=12, max_length=72)


class WorkspaceMemberInput(BaseModel):
    email: str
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


class LinkUpdate(BaseModel):
    destination: str | None = None
    title: str | None = None


class ShareCreate(BaseModel):
    email: str
    days: int | None = 30


class InviteCreate(BaseModel):
    email: str
    full_name: str
    role: Literal["coordinator", "member", "viewer"]
