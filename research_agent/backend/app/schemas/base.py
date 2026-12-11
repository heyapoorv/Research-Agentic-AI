"""
Shared Pydantic base classes used across all schemas.
"""
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AppSchema(BaseModel):
    """Base schema with ORM-mode enabled."""

    model_config = ConfigDict(from_attributes=True)


class TimestampSchema(AppSchema):
    """Adds created_at / updated_at to any response schema."""

    created_at: datetime
    updated_at: datetime
