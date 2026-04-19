"""Common Pydantic schema utilities."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ORMBaseModel(BaseModel):
    """Base schema with ORM compatibility enabled."""

    model_config = ConfigDict(from_attributes=True)


class TimestampedSchema(ORMBaseModel):
    """Base schema for timestamped resources."""

    id: UUID
    created_at: datetime
