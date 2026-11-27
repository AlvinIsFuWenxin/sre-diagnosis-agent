from datetime import datetime

from pydantic import BaseModel, Field


class IncidentIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=10_000)


class Incident(IncidentIn):
    id: int
    created_at: datetime
