from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=80)


class InvitationCreate(BaseModel):
    email: EmailStr
    role: Literal["admin", "member"] = "member"


class InvitationAccept(BaseModel):
    token: str = Field(min_length=32, max_length=128)


class MemberAccessUpdate(BaseModel):
    tables: dict[str, list[str]] = Field(default_factory=dict)
