"""
User Pydantic schemas.
"""
from pydantic import EmailStr

from app.models.enums import UserRole
from app.schemas.base import AppSchema, TimestampSchema


class UserCreate(AppSchema):
    email: EmailStr
    full_name: str | None = None
    password: str


class UserUpdate(AppSchema):
    full_name: str | None = None


class UserResponse(TimestampSchema):
    id: str
    email: str
    full_name: str | None
    role: UserRole
    is_active: bool
